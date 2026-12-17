import json
import shutil
import subprocess
import urllib.parse
import urllib.request
from django.conf import settings
from django.core.management.base import BaseCommand

from config.email_deliverability import extract_domain, get_configured_email_domain

try:
    import dns.resolver  # type: ignore
except ImportError:
    dns = None


def query_dns_records(name: str, rtype: str = "TXT") -> list[str]:
    """
    Query DNS records using dnspython if installed, falling back to dig/nslookup.
    Returns a list of record strings (empty list on lookup failure or offline).
    """
    if dns is not None:
        try:
            resolver = dns.resolver.Resolver()
            resolver.lifetime = 4.0
            answers = resolver.resolve(name, rtype)
            results = []
            for rdata in answers:
                if rtype == "TXT":
                    text = "".join(
                        part.decode("utf-8", errors="ignore") if isinstance(part, bytes) else str(part)
                        for part in getattr(rdata, "strings", [rdata.to_text()])
                    )
                    results.append(text.strip('"'))
                else:
                    results.append(rdata.to_text().strip())
            return results
        except Exception:
            return []

    if shutil.which("dig"):
        try:
            proc = subprocess.run(
                ["dig", "+short", rtype, name],
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
            return [line.strip().strip('"') for line in proc.stdout.splitlines() if line.strip()]
        except Exception:
            return []

    if shutil.which("nslookup"):
        try:
            proc = subprocess.run(
                ["nslookup", f"-type={rtype}", name],
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
            lines = []
            for line in proc.stdout.splitlines():
                stripped = line.strip()
                if rtype == "TXT" and ("text =" in stripped or "v=" in stripped):
                    lines.append(stripped.split("text =", 1)[-1].strip().strip('"'))
                elif rtype == "MX" and "mail exchanger" in stripped:
                    lines.append(stripped.split("=", 1)[-1].strip())
            return lines
        except Exception:
            return []

    # Pure-stdlib DNS-over-HTTPS fallback (works inside slim Python Docker containers without dig/nslookup/dnspython)
    try:
        url = f"https://cloudflare-dns.com/dns-query?name={urllib.parse.quote(name)}&type={urllib.parse.quote(rtype)}"
        req = urllib.request.Request(url, headers={"Accept": "application/dns-json"})
        with urllib.request.urlopen(req, timeout=5) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        results = []
        for ans in payload.get("Answer", []):
            data = str(ans.get("data", "")).strip()
            if data:
                results.append(data.strip('"'))
        return results
    except Exception:
        return []


class Command(BaseCommand):
    help = (
        "Audits ms-ambar email environment completeness, sender domain alignment, "
        "and live DNS records (SPF, DKIM, DMARC, MX)."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--domain",
            type=str,
            default="",
            help="Override target sender domain (defaults to EMAIL_DOMAIN / DEFAULT_FROM_EMAIL).",
        )
        parser.add_argument(
            "--dkim-selector",
            action="append",
            default=[],
            help="Additional DKIM selector(s) to inspect.",
        )

    def handle(self, *args, **options):
        domain = (options.get("domain") or get_configured_email_domain()).strip().lower()
        self.stdout.write(self.style.NOTICE(f"=== EMAIL DELIVERABILITY AUDIT ({domain}) ==="))

        # 1. Environment & Stream Alignment Check
        self.stdout.write("\n[1] Environment & Stream Configuration:")
        transactional_from = getattr(settings, "TRANSACTIONAL_FROM_EMAIL", settings.DEFAULT_FROM_EMAIL)
        marketing_from = getattr(settings, "MARKETING_FROM_EMAIL", settings.DEFAULT_FROM_EMAIL)
        timeout_val = getattr(settings, "EMAIL_TIMEOUT", None)

        env_checks = [
            ("DEFAULT_FROM_EMAIL", getattr(settings, "DEFAULT_FROM_EMAIL", "")),
            ("TRANSACTIONAL_FROM_EMAIL", transactional_from),
            ("MARKETING_FROM_EMAIL", marketing_from),
            ("EMAIL_TIMEOUT", timeout_val),
            ("BREVO_EMAIL_HOST_USER", getattr(settings, "BREVO_EMAIL_HOST_USER", "")),
            ("BREVO_EMAIL_HOST_PASSWORD", bool(getattr(settings, "BREVO_EMAIL_HOST_PASSWORD", ""))),
            ("SES_EMAIL_HOST_USER / AWS_ACCESS_KEY_ID", bool(getattr(settings, "SES_EMAIL_HOST_USER", "") or getattr(settings, "AWS_ACCESS_KEY_ID", ""))),
            ("EMAIL_HOST_USER (Zoho/Default)", getattr(settings, "EMAIL_HOST_USER", "")),
        ]
        for label, val in env_checks:
            status_tag = "OK" if val else "MISSING"
            display_val = "configured" if isinstance(val, bool) and val else (val or "NOT SET")
            self.stdout.write(f"  - {label}: [{status_tag}] {display_val}")

        t_dom = extract_domain(transactional_from)
        m_dom = extract_domain(marketing_from)
        if t_dom == domain and m_dom == domain:
            self.stdout.write(self.style.SUCCESS(f"  - Domain Alignment: OK ({transactional_from} | {marketing_from})"))
        else:
            self.stdout.write(self.style.WARNING(
                f"  - Domain Alignment: MISMATCH (transactional={t_dom}, marketing={m_dom}, expected={domain})"
            ))

        if transactional_from == marketing_from:
            self.stdout.write(self.style.WARNING(
                "  - Stream Separation: transactional and marketing use the same From address. "
                "Recommend setting MARKETING_FROM_EMAIL='Ms Ambar <noticias@msambar.com>'."
            ))
        else:
            self.stdout.write(self.style.SUCCESS("  - Stream Separation: OK (distinct From identities)"))

        # 2. Live DNS Checks
        self.stdout.write("\n[2] Live DNS Authentication Records:")

        # MX
        mx_records = query_dns_records(domain, "MX")
        if mx_records:
            self.stdout.write(self.style.SUCCESS(f"  - MX ({domain}): {', '.join(mx_records)}"))
        else:
            self.stdout.write(self.style.WARNING(f"  - MX ({domain}): No MX records resolved (or DNS unreachable)."))

        # SPF
        txt_records = query_dns_records(domain, "TXT")
        spf_records = [r for r in txt_records if r.lower().startswith("v=spf1")]
        if spf_records:
            self.stdout.write(self.style.SUCCESS(f"  - SPF ({domain}): {spf_records[0]}"))
        else:
            self.stdout.write(self.style.ERROR(
                f"  - SPF ({domain}): MISSING! Recommended TXT: "
                "v=spf1 include:amazonses.com include:spf.brevo.com include:zoho.com ~all"
            ))

        # DKIM
        selectors = list(dict.fromkeys(
            (options.get("dkim_selector") or []) + ["mail", "brevo", "default", "zoho", "s1", "s2"]
        ))
        found_dkim = []
        for sel in selectors:
            dkim_host = f"{sel}._domainkey.{domain}"
            dkim_txt = query_dns_records(dkim_host, "TXT")
            if dkim_txt:
                found_dkim.append((sel, dkim_txt[0][:80]))
        if found_dkim:
            for sel, preview in found_dkim:
                self.stdout.write(self.style.SUCCESS(f"  - DKIM ({sel}._domainkey.{domain}): {preview}..."))
        else:
            self.stdout.write(self.style.WARNING(
                f"  - DKIM: No standard selectors resolved ({', '.join(selectors)}). "
                "Verify Brevo/SES CNAME DKIM records in Cloudflare."
            ))

        # DMARC
        dmarc_host = f"_dmarc.{domain}"
        dmarc_records = [r for r in query_dns_records(dmarc_host, "TXT") if "v=dmarc1" in r.lower()]
        if dmarc_records:
            dmarc_val = dmarc_records[0]
            if "p=reject" in dmarc_val.lower() or "p=quarantine" in dmarc_val.lower():
                self.stdout.write(self.style.SUCCESS(f"  - DMARC ({dmarc_host}): {dmarc_val}"))
            else:
                self.stdout.write(self.style.WARNING(
                    f"  - DMARC ({dmarc_host}): {dmarc_val} (p=none detected; upgrade to p=quarantine with adkim=r; aspf=r once aligned)"
                ))
        else:
            self.stdout.write(self.style.ERROR(
                f"  - DMARC ({dmarc_host}): MISSING! Recommended TXT: "
                f"v=DMARC1; p=quarantine; pct=100; adkim=r; aspf=r; rua=mailto:dmarc-reports@{domain}"
            ))

        self.stdout.write("\n=== AUDIT COMPLETE ===")
