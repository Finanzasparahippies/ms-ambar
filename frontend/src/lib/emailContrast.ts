export interface EmailBgPreset {
  id: string;
  name: string;
  emailBg: string;
  cardBg: string;
  isLight: boolean;
  description: string;
}

export const EMAIL_BG_PRESETS: EmailBgPreset[] = [
  {
    id: 'obsidian',
    name: 'Obsidian Noche',
    emailBg: '#0A0A0A',
    cardBg: '#141416',
    isLight: false,
    description: 'Negro editorial profundo',
  },
  {
    id: 'warm-amber',
    name: 'Ámbar Cálido',
    emailBg: '#FDF8F0',
    cardBg: '#FFFFFF',
    isLight: true,
    description: 'Crema luminoso & blanco',
  },
  {
    id: 'ivory-editorial',
    name: 'Marfil Editorial',
    emailBg: '#FAF7F2',
    cardBg: '#FFFDF9',
    isLight: true,
    description: 'Papel marfil clásico',
  },
  {
    id: 'pure-white',
    name: 'Blanco Puro',
    emailBg: '#FFFFFF',
    cardBg: '#F9FAFB',
    isLight: true,
    description: 'Minimalista de alta lectura',
  },
  {
    id: 'deep-graphite',
    name: 'Grafito Profundo',
    emailBg: '#141416',
    cardBg: '#1C1C21',
    isLight: false,
    description: 'Carbón satinado',
  },
  {
    id: 'golden-sand',
    name: 'Arena Dorada',
    emailBg: '#F5ECE0',
    cardBg: '#FFFDF8',
    isLight: true,
    description: 'Tono cálido de estudio',
  },
];

const HEX_RE = /^#[0-9A-Fa-f]{6}$/;

export function isValidHexColor(value: string): boolean {
  return HEX_RE.test((value || '').trim());
}

export function normalizeHex(value: string): string {
  const trimmed = (value || '').trim();
  if (!trimmed) return '';
  return trimmed.startsWith('#') ? trimmed.toUpperCase() : `#${trimmed.toUpperCase()}`;
}

export function hexToRgb(hex: string): { r: number; g: number; b: number } | null {
  if (!isValidHexColor(hex)) return null;
  const clean = hex.slice(1);
  return {
    r: parseInt(clean.slice(0, 2), 16),
    g: parseInt(clean.slice(2, 4), 16),
    b: parseInt(clean.slice(4, 6), 16),
  };
}

export function getRelativeLuminance(hex: string): number {
  const rgb = hexToRgb(hex);
  if (!rgb) return 0;
  const channel = (c: number) => {
    const s = c / 255;
    return s <= 0.03928 ? s / 12.92 : Math.pow((s + 0.055) / 1.055, 2.4);
  };
  return 0.2126 * channel(rgb.r) + 0.7152 * channel(rgb.g) + 0.0722 * channel(rgb.b);
}

export function isLightColor(hex: string): boolean {
  return getRelativeLuminance(hex) > 0.42;
}

export function getContrastRatio(hexA: string, hexB: string): number {
  const l1 = getRelativeLuminance(hexA);
  const l2 = getRelativeLuminance(hexB);
  const lighter = Math.max(l1, l2);
  const darker = Math.min(l1, l2);
  return (lighter + 0.05) / (darker + 0.05);
}

export interface ContrastBadgeInfo {
  ratio: number;
  level: 'AAA' | 'AA' | 'LOW';
  label: string;
}

export function getContrastBadge(textHex: string, bgHex: string): ContrastBadgeInfo {
  const safeText = isValidHexColor(textHex) ? textHex : isLightColor(bgHex) ? '#1A1A1E' : '#F4F6F0';
  const safeBg = isValidHexColor(bgHex) ? bgHex : '#0C0D13';
  const ratio = getContrastRatio(safeText, safeBg);
  if (ratio >= 7) {
    return { ratio, level: 'AAA', label: `${ratio.toFixed(1)}:1 · AAA Óptimo` };
  }
  if (ratio >= 4.5) {
    return { ratio, level: 'AA', label: `${ratio.toFixed(1)}:1 · AA Legible` };
  }
  return {
    ratio,
    level: 'LOW',
    label: `${ratio.toFixed(1)}:1 · Bajo contraste (recomendado ≥ 4.5:1)`,
  };
}

export interface TemplatePresetColors {
  emailBg: string;
  cardBg: string;
  cardRgb: string;
  accentColor: string;
  borderStyle: string;
  defaultTextColor: string;
}

export function getTemplatePresetColors(templateType: string): TemplatePresetColors {
  switch (templateType) {
    case 'moss':
      return {
        emailBg: '#0B130E',
        cardBg: '#122017',
        cardRgb: '18, 32, 23',
        accentColor: '#82C99B',
        borderStyle: '1px solid #2e4d38',
        defaultTextColor: '#F5FBF7',
      };
    case 'cosmic':
      return {
        emailBg: '#05050F',
        cardBg: '#0C0A1A',
        cardRgb: '12, 10, 26',
        accentColor: '#C084FC',
        borderStyle: '1px solid #4a154b',
        defaultTextColor: '#F4F6F0',
      };
    case 'glow':
      return {
        emailBg: '#0F0B07',
        cardBg: '#1A130C',
        cardRgb: '26, 19, 12',
        accentColor: '#F59E0B',
        borderStyle: '1px solid #d97706',
        defaultTextColor: '#FFFDFA',
      };
    case 'mist':
      return {
        emailBg: '#0F1115',
        cardBg: '#181B22',
        cardRgb: '24, 27, 34',
        accentColor: '#06B6D4',
        borderStyle: '1px solid #374151',
        defaultTextColor: '#F3F4F6',
      };
    case 'minimalist':
    default:
      return {
        emailBg: '#06070B',
        cardBg: '#0C0D13',
        cardRgb: '12, 13, 19',
        accentColor: '#F59E0B',
        borderStyle: '1px solid rgba(255, 255, 255, 0.05)',
        defaultTextColor: '#F4F6F0',
      };
  }
}

export function safeParseCustomStyles(raw: unknown): Record<string, any> {
  if (!raw) return {};
  if (typeof raw === 'object') return raw as Record<string, any>;
  if (typeof raw === 'string') {
    try {
      const parsed = JSON.parse(raw);
      return parsed && typeof parsed === 'object' ? parsed : {};
    } catch {
      return {};
    }
  }
  return {};
}

const ALLOWED_PREVIEW_TAGS = new Set([
  'p', 'div', 'span', 'br', 'hr',
  'strong', 'b', 'em', 'i', 'u', 's', 'strike',
  'h1', 'h2', 'h3', 'h4', 'blockquote',
  'ul', 'ol', 'li', 'a', 'img',
  'table', 'thead', 'tbody', 'tr', 'td', 'th',
]);

const ALLOWED_PREVIEW_ATTRS: Record<string, Set<string>> = {
  '*': new Set(['style', 'align', 'class', 'data-inline-block']),
  a: new Set(['href', 'title', 'target', 'rel', 'style', 'class']),
  img: new Set(['src', 'alt', 'width', 'height', 'style', 'class', 'align']),
  table: new Set(['width', 'cellpadding', 'cellspacing', 'border', 'bgcolor', 'role', 'style', 'align', 'class']),
  td: new Set(['width', 'align', 'valign', 'bgcolor', 'colspan', 'rowspan', 'style', 'class']),
  th: new Set(['width', 'align', 'valign', 'bgcolor', 'colspan', 'rowspan', 'style', 'class']),
};

const ALLOWED_PREVIEW_CSS = new Set([
  'color', 'background-color', 'background',
  'font-size', 'font-family', 'font-weight', 'font-style',
  'text-align', 'text-decoration', 'text-transform', 'letter-spacing',
  'line-height', 'margin', 'margin-top', 'margin-bottom', 'margin-left', 'margin-right',
  'padding', 'padding-top', 'padding-bottom', 'padding-left', 'padding-right',
  'border', 'border-top', 'border-bottom', 'border-left', 'border-right', 'border-radius',
  'box-shadow', 'object-fit',
  'width', 'max-width', 'height', 'display', 'vertical-align', 'box-sizing',
  'list-style-type',
]);

const DANGEROUS_CSS_PATTERN = /(expression\s*\(|javascript\s*:|vbscript\s*:|behavior\s*:|@import|-moz-binding|url\s*\(\s*["']?\s*(?:javascript|data|vbscript):)/i;

function sanitizeInlineCss(styleValue: string): string {
  if (!styleValue || DANGEROUS_CSS_PATTERN.test(styleValue)) return '';
  const safe: string[] = [];
  for (const decl of styleValue.split(';')) {
    const colonIdx = decl.indexOf(':');
    if (colonIdx === -1) continue;
    const prop = decl.slice(0, colonIdx).trim().toLowerCase();
    const val = decl.slice(colonIdx + 1).trim();
    if (ALLOWED_PREVIEW_CSS.has(prop) && val && !DANGEROUS_CSS_PATTERN.test(val)) {
      safe.push(`${prop}: ${val}`);
    }
  }
  return safe.join('; ');
}

function isSafePreviewUrl(raw: string, isImg = false): boolean {
  const v = raw.trim();
  if (!v) return false;
  const lower = v.toLowerCase();
  if (lower.startsWith('javascript:') || lower.startsWith('vbscript:') || lower.startsWith('data:')) {
    return false;
  }
  if (v.startsWith('/') || v.startsWith('#')) return true;
  if (isImg) {
    return /^https:\/\//i.test(v) || /^http:\/\/(localhost|127\.0\.0\.1)(:\d+)?\//i.test(v);
  }
  return /^(https?:\/\/|mailto:)/i.test(v);
}

/**
 * Clamp a numeric px value strictly within [min, max] to prevent CSS/layout abuse.
 */
export function clampPx(value: string | number | null | undefined, min: number, max: number, fallback: string): string {
  if (value === null || value === undefined) return fallback;
  const raw = String(value).trim();
  if (!raw) return fallback;
  if (raw === '100%' || raw === '9999px') return raw;
  const match = raw.match(/^(-?\d+(?:\.\d+)?)px$/i) || raw.match(/^(\d+(?:\.\d+)?)$/);
  if (!match) return fallback;
  const num = Math.round(parseFloat(match[1]));
  if (!Number.isFinite(num)) return fallback;
  return `${Math.max(min, Math.min(max, num))}px`;
}

export function sanitizePreviewHtml(rawHtml: string): string {
  if (!rawHtml) return '';

  // Strict DOMParser allowlist sanitization in browser / jsdom environments
  if (typeof DOMParser !== 'undefined') {
    try {
      const parser = new DOMParser();
      const doc = parser.parseFromString(`<body>${rawHtml}</body>`, 'text/html');
      const sanitizeNode = (node: Node) => {
        const children = Array.from(node.childNodes);
        for (const child of children) {
          if (child.nodeType === 1) {
            const el = child as Element;
            const tag = el.tagName.toLowerCase();
            if (!ALLOWED_PREVIEW_TAGS.has(tag)) {
              if (['script', 'style', 'iframe', 'object', 'embed', 'svg', 'math', 'link', 'meta', 'base', 'form'].includes(tag)) {
                el.remove();
              } else {
                // Unwrap unknown non-dangerous inline/block tags while keeping sanitized children
                sanitizeNode(el);
                while (el.firstChild) {
                  node.insertBefore(el.firstChild, el);
                }
                el.remove();
              }
              continue;
            }
            const allowedForTag = ALLOWED_PREVIEW_ATTRS[tag] || ALLOWED_PREVIEW_ATTRS['*'];
            for (const attr of Array.from(el.attributes)) {
              const attrName = attr.name.toLowerCase();
              if (attrName.startsWith('on') || !allowedForTag.has(attrName)) {
                el.removeAttribute(attr.name);
                continue;
              }
              if (attrName === 'style') {
                const cleanedStyle = sanitizeInlineCss(attr.value);
                if (cleanedStyle) el.setAttribute('style', cleanedStyle);
                else el.removeAttribute('style');
              } else if (attrName === 'href') {
                if (!isSafePreviewUrl(attr.value, false)) el.setAttribute('href', '#');
              } else if (attrName === 'src') {
                if (!isSafePreviewUrl(attr.value, true)) el.removeAttribute('src');
              }
            }
            sanitizeNode(el);
          } else if (child.nodeType === 8) {
            // Remove HTML comments
            child.remove();
          }
        }
      };
      sanitizeNode(doc.body);
      return doc.body.innerHTML;
    } catch {
      // Fallback to regex sanitizer below
    }
  }

  return rawHtml
    .replace(/<\s*(script|iframe|object|embed|svg|style|link|meta|form)[^>]*>[\s\S]*?<\s*\/\s*\1\s*>/gi, '')
    .replace(/<\s*(script|iframe|object|embed|svg|style|link|meta|form)[^>]*\/?>/gi, '')
    .replace(/\son[a-z]+\s*=\s*(?:"[^"]*"|'[^']*'|[^\s>]+)/gi, '')
    .replace(/(href|src)\s*=\s*(["'])\s*(?:javascript|vbscript|data:text\/html)[^"']*\2/gi, '$1="#"');
}
