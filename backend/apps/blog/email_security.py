"""
AppSec & WCAG utilities for Ms Ambar Email Campaign Studio.
Provides strict HEX validation, HTTPS/media URL allowlisting,
XSS HTML/CSS sanitization, and WCAG luminance/contrast helpers.
"""
import html
import re
from html.parser import HTMLParser
from urllib.parse import urlparse
from rest_framework import serializers

HEX_COLOR_RE = re.compile(r'^#[0-9A-Fa-f]{6}$')

ALLOWED_EMAIL_TAGS = {
    'p', 'div', 'span', 'br', 'hr',
    'strong', 'b', 'em', 'i', 'u', 's', 'strike',
    'h1', 'h2', 'h3', 'h4', 'blockquote',
    'ul', 'ol', 'li', 'a', 'img',
    'table', 'thead', 'tbody', 'tr', 'td', 'th',
}

VOID_TAGS = {'br', 'hr', 'img'}

DANGEROUS_TAGS = {
    'script', 'iframe', 'object', 'embed', 'svg', 'math',
    'style', 'link', 'meta', 'base', 'form', 'input', 'button', 'textarea', 'select',
}

ALLOWED_ATTRS = {
    '*': {'style', 'align', 'class', 'data-inline-block'},
    'a': {'href', 'title', 'target', 'rel', 'style', 'class'},
    'img': {'src', 'alt', 'width', 'height', 'style', 'class', 'align'},
    'table': {'width', 'cellpadding', 'cellspacing', 'border', 'bgcolor', 'role', 'style', 'align', 'class'},
    'td': {'width', 'align', 'valign', 'bgcolor', 'colspan', 'rowspan', 'style', 'class'},
    'th': {'width', 'align', 'valign', 'bgcolor', 'colspan', 'rowspan', 'style', 'class'},
}

ALLOWED_CSS_PROPS = {
    'color', 'background-color', 'background',
    'font-size', 'font-family', 'font-weight', 'font-style',
    'text-align', 'text-decoration', 'text-transform', 'letter-spacing',
    'line-height', 'margin', 'margin-top', 'margin-bottom', 'margin-left', 'margin-right',
    'padding', 'padding-top', 'padding-bottom', 'padding-left', 'padding-right',
    'border', 'border-top', 'border-bottom', 'border-left', 'border-right', 'border-radius',
    'box-shadow', 'object-fit',
    'width', 'max-width', 'height', 'display', 'vertical-align', 'box-sizing',
    'list-style-type',
}

DANGEROUS_CSS_RE = re.compile(
    r'(expression\s*\(|javascript\s*:|vbscript\s*:|behavior\s*:|@import|-moz-binding|url\s*\(\s*["\']?\s*(?:javascript|data|vbscript):)',
    re.IGNORECASE,
)


def validate_hex_color(value: str, field_name: str = 'color', allow_empty: bool = True) -> str:
    """Validate that a color string is strictly #RRGGBB (prevents CSS injection)."""
    if value is None:
        return '' if allow_empty else _raise_hex_error(field_name)
    cleaned = str(value).strip()
    if not cleaned:
        if allow_empty:
            return ''
        _raise_hex_error(field_name)
    if not HEX_COLOR_RE.match(cleaned):
        _raise_hex_error(field_name)
    return cleaned.upper()


def _raise_hex_error(field_name: str):
    raise serializers.ValidationError({
        field_name: f"El color '{field_name}' debe tener formato hexadecimal estricto #RRGGBB."
    })


def validate_safe_url(url: str, *, allow_empty: bool = True, require_https_for_external: bool = False) -> str:
    """
    Rejects javascript:/data:/vbscript: URLs.
    Allows relative /media/ or / paths, and https:// (or http:// when not strict HTTPS).
    """
    if not url:
        return '' if allow_empty else ''
    cleaned = str(url).strip()
    if not cleaned or cleaned == '#':
        return cleaned

    lower = cleaned.lower()
    if lower.startswith(('javascript:', 'vbscript:', 'data:')):
        raise serializers.ValidationError("URL no permitida por políticas de seguridad.")

    if cleaned.startswith('/'):
        return cleaned

    parsed = urlparse(cleaned)
    if parsed.scheme in ('https', 'mailto'):
        return cleaned
    if parsed.scheme == 'http' and not require_https_for_external:
        return cleaned

    raise serializers.ValidationError(
        "Las URLs externas deben usar protocolo seguro HTTPS."
    )


def _sanitize_inline_style(style_value: str) -> str:
    if not style_value or DANGEROUS_CSS_RE.search(style_value):
        return ''
    safe_declarations = []
    for decl in style_value.split(';'):
        if ':' not in decl:
            continue
        prop, val = decl.split(':', 1)
        prop_clean = prop.strip().lower()
        val_clean = val.strip()
        if prop_clean in ALLOWED_CSS_PROPS and val_clean and not DANGEROUS_CSS_RE.search(val_clean):
            safe_declarations.append(f"{prop_clean}: {val_clean}")
    return '; '.join(safe_declarations)


def _is_safe_attr_url(val: str, is_img: bool = False) -> bool:
    if not val:
        return False
    v = val.strip()
    lower = v.lower()
    if lower.startswith(('javascript:', 'vbscript:', 'data:')):
        return False
    if v.startswith('/') or v.startswith('#'):
        return True
    parsed = urlparse(v)
    if is_img:
        return parsed.scheme == 'https' or (parsed.scheme == 'http' and parsed.hostname in ('localhost', '127.0.0.1'))
    return parsed.scheme in ('https', 'http', 'mailto')


class _EmailHTMLSanitizer(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.output = []
        self._skip_depth = 0

    def handle_starttag(self, tag, attrs):
        tag_l = tag.lower()
        if tag_l in DANGEROUS_TAGS:
            if tag_l not in VOID_TAGS:
                self._skip_depth += 1
            return
        if self._skip_depth > 0 or tag_l not in ALLOWED_EMAIL_TAGS:
            return

        allowed_for_tag = ALLOWED_ATTRS.get(tag_l, ALLOWED_ATTRS['*'])
        attr_parts = []
        for attr_name, attr_val in attrs:
            if not attr_name:
                continue
            name_l = attr_name.lower()
            if name_l.startswith('on') or name_l not in allowed_for_tag:
                continue
            val = '' if attr_val is None else str(attr_val)
            if name_l == 'style':
                val = _sanitize_inline_style(val)
                if not val:
                    continue
            elif name_l == 'href':
                if not _is_safe_attr_url(val, is_img=False):
                    continue
            elif name_l == 'src':
                if not _is_safe_attr_url(val, is_img=True):
                    continue
            attr_parts.append(f'{name_l}="{html.escape(val, quote=True)}"')

        attr_str = (' ' + ' '.join(attr_parts)) if attr_parts else ''
        if tag_l in VOID_TAGS:
            self.output.append(f'<{tag_l}{attr_str} />')
        else:
            self.output.append(f'<{tag_l}{attr_str}>')

    def handle_endtag(self, tag):
        tag_l = tag.lower()
        if tag_l in DANGEROUS_TAGS:
            if tag_l not in VOID_TAGS and self._skip_depth > 0:
                self._skip_depth -= 1
            return
        if self._skip_depth > 0 or tag_l not in ALLOWED_EMAIL_TAGS or tag_l in VOID_TAGS:
            return
        self.output.append(f'</{tag_l}>')

    def handle_data(self, data):
        if self._skip_depth == 0:
            self.output.append(html.escape(data, quote=False))

    def handle_entityref(self, name):
        if self._skip_depth == 0:
            self.output.append(f'&{name};')

    def handle_charref(self, name):
        if self._skip_depth == 0:
            self.output.append(f'&#{name};')


def sanitize_email_html(raw_html: str) -> str:
    """Sanitize rich-text email HTML against stored XSS while preserving safe email markup."""
    if not raw_html:
        return ''
    parser = _EmailHTMLSanitizer()
    parser.feed(str(raw_html))
    parser.close()
    return ''.join(parser.output)


def _hex_to_rgb(hex_str: str):
    clean = hex_str.lstrip('#')
    return int(clean[0:2], 16), int(clean[2:4], 16), int(clean[4:6], 16)


def relative_luminance(hex_str: str) -> float:
    """Compute WCAG 2.1 relative luminance for a #RRGGBB hex color."""
    if not HEX_COLOR_RE.match(hex_str or ''):
        return 0.0
    r, g, b = _hex_to_rgb(hex_str)

    def _chan(c: int) -> float:
        s = c / 255.0
        return s / 12.92 if s <= 0.03928 else ((s + 0.055) / 1.055) ** 2.4

    return 0.2126 * _chan(r) + 0.7152 * _chan(g) + 0.0722 * _chan(b)


def is_light_hex(hex_str: str) -> bool:
    """Return True if the hex color is perceptually light (luminance > 0.42)."""
    return relative_luminance(hex_str) > 0.42


def compute_contrast_ratio(hex1: str, hex2: str) -> float:
    """Compute WCAG 2.1 contrast ratio (1.0 to 21.0)."""
    l1 = relative_luminance(hex1)
    l2 = relative_luminance(hex2)
    lighter, darker = max(l1, l2), min(l1, l2)
    return (lighter + 0.05) / (darker + 0.05)
