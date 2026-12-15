import React, { createContext, useContext, useEffect, useState, useRef } from 'react';
import axios from 'axios';
import { getApiUrl, getRelativeLuminance, getAccessibleTextColor } from '../lib/utils';

export interface SectionThemeSpec {
  bg_color?: string;
  bg_gradient?: string;
  bg_gradient_start?: string;
  bg_gradient_end?: string;
  text_color?: string;
  heading_color?: string;
  subtitle_color?: string;
  accent_color?: string;
  card_bg?: string;
  card_box_shadow?: string;
  button_bg?: string;
  button_bg_end?: string;
  button_style?: ButtonStyle;
  button_text?: string;
  button_hover_bg?: string;
  button_hover_text?: string;
  button_focus_ring?: string;
  card_hover_bg?: string;
  card_hover_border?: string;
  card_focus_ring?: string;
  element_hover_color?: string;
  element_focus_ring?: string;
  border_color?: string;
  border_width?: string;
  border_opacity?: number;
  border_style_preset?: string;
  particle_shape?: string;
  particle_density?: number;
  particle_speed?: number;
  particle_color?: string;
  particle_shadow?: string;
  card_style?: string;
  animation_preset?: string;
  image_filter?: string;
  custom_css?: string;
  timeline_glow?: string;
  timeline_hover_balloon?: boolean;
  // Biography section configuration
  bio_badge?: string;
  bio_title?: string;
  bio_paragraphs?: string[];
  bio_content?: string;
  bio_image?: string;
  bio_location?: string;
  bio_cta_text?: string;
  bio_cta_url?: string;
}

export type BorderRadiusScale = 'sharp' | 'modern' | 'soft' | 'pill';
export type SurfaceStyle = 'solid' | 'glass_subtle' | 'glass_deep';
export type ButtonVariant = 'solid' | 'gradient' | 'outline';
export type ButtonShape = 'PILL' | 'ROUNDED' | 'SOFT' | 'SHARP' | 'CHAMFERED';
export type ButtonStyle = 'SOLID' | 'GRADIENT' | 'OUTLINE' | 'GLASS' | 'NEON_GLOW';
export type ButtonAnimation = 'NONE' | 'MAGNETIC_LIFT' | 'SHIMMER' | 'PULSE_GLOW' | 'BORDER_BEAM';

export interface ThemeConfig {
  presetName?: string;
  bgPrimary?: string;
  bgSurface?: string;
  textPrimary?: string;
  textMuted?: string;
  accentPrimary?: string;
  accentSecondary?: string;
  fontHeading?: string;
  fontBody?: string;
  borderRadiusScale?: BorderRadiusScale;
  surfaceStyle?: SurfaceStyle;
  buttonVariant?: ButtonVariant;
  logoUrl?: string;
  faviconUrl?: string;
  updatedAt?: string | null;
  themeMode?: 'global' | 'section';
  primaryColor: string;
  secondaryColor: string;
  backgroundStart: string;
  backgroundEnd: string;
  backgroundGradient?: string;
  accentColor: string;
  cardBackground: string;
  cardBoxShadow?: string;
  borderWidth?: string;
  borderOpacity?: number;
  borderStylePreset?: string;
  textColor: string;
  headingColor?: string;
  subtitleColor?: string;
  buttonBg?: string;
  buttonBgEnd?: string;
  buttonText?: string;
  buttonShape?: ButtonShape;
  buttonStyle?: ButtonStyle;
  buttonAnimation?: ButtonAnimation;
  buttonHoverBg?: string;
  buttonHoverText?: string;
  buttonFocusRing?: string;
  cardHoverBg?: string;
  cardHoverBorder?: string;
  cardFocusRing?: string;
  elementHoverColor?: string;
  elementFocusRing?: string;
  borderColor?: string;
  particleShape: string;
  particleDensity: number;
  particleSpeed: number;
  particleColor: string;
  particleShadow: string;
  cardStyle: string;
  backgroundPattern: string;
  fontPreset: string;
  animationPreset?: string;
  imageFilter?: string;
  customCss: string;
  bioBadge?: string;
  bioTitle?: string;
  bioContent?: string;
  bioImage?: string;
  bioLocation?: string;
  bioCtaText?: string;
  bioCtaUrl?: string;
  sectionThemes?: Record<string, SectionThemeSpec>;
  eventId?: number | null;
  eventTitle?: string | null;
}

export interface ExecutivePreset {
  id: string;
  name: string;
  tagline: string;
  bgPrimary: string;
  bgSurface: string;
  accentPrimary: string;
  accentSecondary: string;
  textPrimary: string;
  textMuted: string;
  headingColor: string;
  fontHeading: string;
  fontBody: string;
  borderRadiusScale: BorderRadiusScale;
  surfaceStyle: SurfaceStyle;
  buttonVariant: ButtonVariant;
}

export const EXECUTIVE_PRESETS: ExecutivePreset[] = [
  {
    id: 'ambar-imperial',
    name: 'Ámbar Imperial',
    tagline: 'Firma dorada & noche orgánica',
    bgPrimary: '#080C0A',
    bgSurface: '#0C0F0D',
    accentPrimary: '#E5A93B',
    accentSecondary: '#22A6B7',
    textPrimary: '#F4F6F0',
    textMuted: '#9CA3AF',
    headingColor: '#E5A93B',
    fontHeading: 'cormorant',
    fontBody: 'outfit',
    borderRadiusScale: 'soft',
    surfaceStyle: 'glass_subtle',
    buttonVariant: 'solid',
  },
  {
    id: 'obsidian-nocturno',
    name: 'Obsidian Nocturno',
    tagline: 'Editorial neón & cristal profundo',
    bgPrimary: '#050507',
    bgSurface: '#101016',
    accentPrimary: '#A78BFA',
    accentSecondary: '#EC4899',
    textPrimary: '#F8FAFC',
    textMuted: '#94A3B8',
    headingColor: '#A78BFA',
    fontHeading: 'syne',
    fontBody: 'inter',
    borderRadiusScale: 'modern',
    surfaceStyle: 'glass_deep',
    buttonVariant: 'gradient',
  },
  {
    id: 'marfil-editorial',
    name: 'Marfil Editorial',
    tagline: 'Alta costura luminosa & prensa',
    bgPrimary: '#F7F4EE',
    bgSurface: '#FFFFFF',
    accentPrimary: '#9A5B13',
    accentSecondary: '#1F4E5F',
    textPrimary: '#1A1815',
    textMuted: '#6B655B',
    headingColor: '#9A5B13',
    fontHeading: 'cinzel',
    fontBody: 'dm-sans',
    borderRadiusScale: 'sharp',
    surfaceStyle: 'solid',
    buttonVariant: 'outline',
  },
  {
    id: 'bronce-grafito',
    name: 'Bronce & Grafito',
    tagline: 'Sobrio, cálido & arquitectónico',
    bgPrimary: '#121212',
    bgSurface: '#1C1B19',
    accentPrimary: '#D49B54',
    accentSecondary: '#6E8F82',
    textPrimary: '#F2EFE9',
    textMuted: '#A69F95',
    headingColor: '#D49B54',
    fontHeading: 'cormorant',
    fontBody: 'plus-jakarta',
    borderRadiusScale: 'soft',
    surfaceStyle: 'glass_subtle',
    buttonVariant: 'solid',
  },
];

const ALLOWED_FONT_HEADINGS = new Set(['cormorant', 'outfit', 'cinzel', 'syne']);
const ALLOWED_FONT_BODIES = new Set(['outfit', 'inter', 'dm-sans', 'plus-jakarta']);
const ALLOWED_RADIUS_SCALES = new Set<BorderRadiusScale>(['sharp', 'modern', 'soft', 'pill']);
const ALLOWED_SURFACE_STYLES = new Set<SurfaceStyle>(['solid', 'glass_subtle', 'glass_deep']);
const ALLOWED_BUTTON_VARIANTS = new Set<ButtonVariant>(['solid', 'gradient', 'outline']);
const ALLOWED_BUTTON_SHAPES = new Set<ButtonShape>(['PILL', 'ROUNDED', 'SOFT', 'SHARP', 'CHAMFERED']);
const ALLOWED_BUTTON_STYLES = new Set<ButtonStyle>(['SOLID', 'GRADIENT', 'OUTLINE', 'GLASS', 'NEON_GLOW']);
const ALLOWED_BUTTON_ANIMATIONS = new Set<ButtonAnimation>(['NONE', 'MAGNETIC_LIFT', 'SHIMMER', 'PULSE_GLOW', 'BORDER_BEAM']);

function sanitizePreviewPayload(raw: unknown): Partial<ThemeConfig> | null {
  if (!raw || typeof raw !== 'object' || Array.isArray(raw)) return null;
  const src = raw as Record<string, any>;
  const safe: Partial<ThemeConfig> = {};

  const hexKeys: (keyof ThemeConfig)[] = [
    'bgPrimary', 'bgSurface', 'textPrimary', 'textMuted',
    'accentPrimary', 'accentSecondary', 'headingColor',
    'primaryColor', 'secondaryColor', 'backgroundStart', 'backgroundEnd',
    'cardBackground', 'textColor', 'buttonBg', 'buttonBgEnd', 'buttonText',
  ];
  for (const k of hexKeys) {
    if (typeof src[k] === 'string' && isValidHexColor(src[k])) {
      (safe as any)[k] = src[k].trim();
    }
  }
  if (typeof src.fontHeading === 'string' && ALLOWED_FONT_HEADINGS.has(src.fontHeading)) {
    safe.fontHeading = src.fontHeading;
    safe.fontPreset = src.fontHeading;
  }
  if (typeof src.fontBody === 'string' && ALLOWED_FONT_BODIES.has(src.fontBody)) {
    safe.fontBody = src.fontBody;
  }
  if (typeof src.borderRadiusScale === 'string' && ALLOWED_RADIUS_SCALES.has(src.borderRadiusScale as BorderRadiusScale)) {
    safe.borderRadiusScale = src.borderRadiusScale as BorderRadiusScale;
  }
  if (typeof src.surfaceStyle === 'string' && ALLOWED_SURFACE_STYLES.has(src.surfaceStyle as SurfaceStyle)) {
    safe.surfaceStyle = src.surfaceStyle as SurfaceStyle;
  }
  if (typeof src.buttonVariant === 'string' && ALLOWED_BUTTON_VARIANTS.has(src.buttonVariant as ButtonVariant)) {
    safe.buttonVariant = src.buttonVariant as ButtonVariant;
  }
  if (typeof src.buttonShape === 'string' && ALLOWED_BUTTON_SHAPES.has(src.buttonShape as ButtonShape)) {
    safe.buttonShape = src.buttonShape as ButtonShape;
  }
  if (typeof src.buttonStyle === 'string' && ALLOWED_BUTTON_STYLES.has(src.buttonStyle as ButtonStyle)) {
    safe.buttonStyle = src.buttonStyle as ButtonStyle;
  }
  if (typeof src.buttonAnimation === 'string' && ALLOWED_BUTTON_ANIMATIONS.has(src.buttonAnimation as ButtonAnimation)) {
    safe.buttonAnimation = src.buttonAnimation as ButtonAnimation;
  }
  if (typeof src.logoUrl === 'string' && isSafeAssetUrl(src.logoUrl)) {
    safe.logoUrl = src.logoUrl.trim();
  }
  if (typeof src.faviconUrl === 'string' && isSafeAssetUrl(src.faviconUrl)) {
    safe.faviconUrl = src.faviconUrl.trim();
  }
  if (src.themeMode === 'global' || src.themeMode === 'section') {
    safe.themeMode = src.themeMode;
  }
  if (src.sectionThemes && typeof src.sectionThemes === 'object' && !Array.isArray(src.sectionThemes)) {
    safe.sectionThemes = src.sectionThemes;
  }
  return safe;
}

const LOCAL_STORAGE_PUBLISHED_KEY = 'ms_ambar_published_theme_v3';
const SESSION_STORAGE_DRAFT_KEY = 'ms_ambar_theme_draft_v1';
const SESSION_STORAGE_EDITOR_FLAG = 'ms_ambar_live_editor';
const HEX_COLOR_RE = /^#[0-9A-Fa-f]{6}$/;

export function isValidHexColor(val?: string): boolean {
  return !!val && typeof val === 'string' && HEX_COLOR_RE.test(val.trim());
}

export function isSafeAssetUrl(val?: string): boolean {
  if (!val || typeof val !== 'string') return false;
  const trimmed = val.trim();
  if (trimmed.startsWith('/') && !trimmed.startsWith('//')) return true;
  if (trimmed.startsWith('https://')) return true;
  return false;
}

/**
 * Sanitizador Anti-XSS para cadenas de propiedades CSS (Degradados, Sombras y Reglas custom).
 * Neutraliza tokens peligrosos como `javascript:`, `expression(`, `behavior:`, `url(data:`, etc.
 */
export function sanitizeCssProperty(value?: string, fallback = ''): string {
  if (!value || typeof value !== 'string') return fallback;
  const lower = value.toLowerCase();
  const forbidden = ['javascript:', 'expression(', 'behavior:', 'url(data:', '<script', '</script', '@import', 'binding:'];
  for (const token of forbidden) {
    if (lower.includes(token)) {
      console.warn(`[Anti-XSS Sanitizer] Token inseguro "${token}" detectado en propiedad CSS. Aplicando fallback seguro.`);
      return fallback;
    }
  }
  return value;
}

const DEFAULT_THEME: ThemeConfig = {
  presetName: 'ambar-imperial',
  bgPrimary: '#080C0A',
  bgSurface: '#0C0F0D',
  textPrimary: '#F4F6F0',
  textMuted: '#9CA3AF',
  accentPrimary: '#E5A93B',
  accentSecondary: '#22A6B7',
  fontHeading: 'cormorant',
  fontBody: 'outfit',
  borderRadiusScale: 'soft',
  surfaceStyle: 'glass_subtle',
  buttonVariant: 'solid',
  logoUrl: '/logos/ms_ambar_logo_b.png',
  faviconUrl: '/favicon.ico',
  updatedAt: null,
  themeMode: 'global',
  primaryColor: '#E5A93B',
  secondaryColor: '#22A6B7',
  backgroundStart: '#080C0A',
  backgroundEnd: '#040605',
  backgroundGradient: '',
  accentColor: '#9F2B00',
  cardBackground: '#0C0F0D',
  cardBoxShadow: '',
  borderWidth: '1px',
  borderOpacity: 0.25,
  borderStylePreset: 'solid',
  textColor: '#F4F6F0',
  headingColor: '#E5A93B',
  subtitleColor: '#F4F6F0',
  buttonBg: '#E5A93B',
  buttonBgEnd: '#22A6B7',
  buttonText: '#080C0A',
  buttonShape: 'ROUNDED',
  buttonStyle: 'SOLID',
  buttonAnimation: 'MAGNETIC_LIFT',
  buttonHoverBg: '#FFC048',
  buttonHoverText: '#080C0A',
  buttonFocusRing: '#E5A93B',
  cardHoverBg: '#121714',
  cardHoverBorder: '#E5A93B',
  cardFocusRing: '#22A6B7',
  elementHoverColor: '#FFC048',
  elementFocusRing: '#E5A93B',
  borderColor: 'rgba(229, 169, 59, 0.25)',
  particleShape: 'moon',
  particleDensity: 65,
  particleSpeed: 1.0,
  particleColor: '',
  particleShadow: '',
  cardStyle: 'rounded-2xl',
  backgroundPattern: 'stars',
  fontPreset: 'cormorant',
  animationPreset: 'none',
  imageFilter: 'none',
  customCss: '',
  bioBadge: 'La Cantautora',
  bioTitle: 'Ms. Ambar',
  bioContent: '',
  bioImage: '/Images/Inicio_Biografia.jpg',
  bioLocation: 'Hermosillo • México',
  bioCtaText: 'Ver Próximos Eventos',
  bioCtaUrl: '/tour',
  sectionThemes: {},
  eventId: null,
  eventTitle: null,
};

interface EventThemeContextType {
  theme: ThemeConfig;
  serverTheme: ThemeConfig;
  loading: boolean;
  setThemeOverride: (override: Partial<ThemeConfig>) => void;
  commitPublishedTheme: (saved: Partial<ThemeConfig>) => void;
  discardDraftChanges: () => void;
  fetchThemeForEvent: (eventId?: number | string) => Promise<void>;
  getSectionTheme: (sectionKey: string) => SectionThemeSpec;
  resetThemeToDefaults: () => void;
  clearSectionOverrides: () => void;
}

const EventThemeContext = createContext<EventThemeContextType>({
  theme: DEFAULT_THEME,
  serverTheme: DEFAULT_THEME,
  loading: true,
  setThemeOverride: () => {},
  commitPublishedTheme: () => {},
  discardDraftChanges: () => {},
  fetchThemeForEvent: async () => {},
  getSectionTheme: () => ({}),
  resetThemeToDefaults: () => {},
  clearSectionOverrides: () => {},
});

export const useEventTheme = () => useContext(EventThemeContext);

// Convert hex to RGB channels string "r g b" (Space-separated for Tailwind CSS v3 / CSS Color Level 4)
export function hexToRgbChannels(hex?: string, fallback = '229 169 59'): string {
  if (!hex || typeof hex !== 'string') return fallback;
  let cleanHex = hex.replace('#', '').trim();
  if (cleanHex.length === 3) {
    cleanHex = cleanHex.split('').map(c => c + c).join('');
  }
  if (cleanHex.length !== 6) return fallback;
  const num = parseInt(cleanHex, 16);
  if (isNaN(num)) return fallback;
  const r = (num >> 16) & 255;
  const g = (num >> 8) & 255;
  const b = num & 255;
  return `${r} ${g} ${b}`;
}

export const EventThemeContextProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [theme, setTheme] = useState<ThemeConfig>(DEFAULT_THEME);
  const [serverTheme, setServerTheme] = useState<ThemeConfig>(DEFAULT_THEME);
  const [loading, setLoading] = useState<boolean>(true);

  const mapServerResponseToThemeConfig = (d: any): ThemeConfig => {
    const accentPrimary = d.accent_primary || d.primary_color || DEFAULT_THEME.primaryColor;
    const accentSecondary = d.accent_secondary || d.secondary_color || DEFAULT_THEME.secondaryColor;
    const bgPrimary = d.bg_primary || d.background_start || DEFAULT_THEME.backgroundStart;
    const bgSurface = d.bg_surface || d.card_background || DEFAULT_THEME.cardBackground;
    const textPrimary = d.text_primary || d.text_color || DEFAULT_THEME.textColor;
    const textMuted = d.text_muted || DEFAULT_THEME.textMuted || '#9CA3AF';
    const fontHeading = d.font_heading || d.font_preset || DEFAULT_THEME.fontPreset;
    const fontBody = d.font_body || DEFAULT_THEME.fontBody || 'outfit';
    const borderRadiusScale = d.border_radius_scale || DEFAULT_THEME.borderRadiusScale || 'soft';
    const surfaceStyle = d.surface_style || DEFAULT_THEME.surfaceStyle || 'glass_subtle';
    const buttonVariant = d.button_variant || DEFAULT_THEME.buttonVariant || 'solid';

    return {
      presetName: d.preset_name || DEFAULT_THEME.presetName,
      bgPrimary,
      bgSurface,
      textPrimary,
      textMuted,
      accentPrimary,
      accentSecondary,
      fontHeading,
      fontBody,
      borderRadiusScale,
      surfaceStyle,
      buttonVariant,
      logoUrl: isSafeAssetUrl(d.logo_url) ? d.logo_url : DEFAULT_THEME.logoUrl,
      faviconUrl: isSafeAssetUrl(d.favicon_url) ? d.favicon_url : DEFAULT_THEME.faviconUrl,
      updatedAt: d.updated_at || null,
      themeMode: d.theme_mode || 'global',
      primaryColor: accentPrimary,
      secondaryColor: accentSecondary,
      backgroundStart: bgPrimary,
      backgroundEnd: d.background_end || bgPrimary || DEFAULT_THEME.backgroundEnd,
      backgroundGradient: d.background_gradient || DEFAULT_THEME.backgroundGradient,
      accentColor: d.accent_color || DEFAULT_THEME.accentColor,
      cardBackground: bgSurface,
      cardBoxShadow: d.card_box_shadow || DEFAULT_THEME.cardBoxShadow,
      borderWidth: d.border_width || DEFAULT_THEME.borderWidth,
      borderOpacity: d.border_opacity ?? DEFAULT_THEME.borderOpacity,
      borderStylePreset: d.border_style_preset || DEFAULT_THEME.borderStylePreset,
      textColor: textPrimary,
      headingColor: d.heading_color || accentPrimary,
      subtitleColor: d.subtitle_color || textPrimary,
      buttonBg: d.button_bg || accentPrimary,
      buttonBgEnd: d.button_bg_end || accentSecondary,
      buttonText: d.button_text || getAccessibleTextColor(d.button_bg || accentPrimary, bgPrimary),
      buttonShape: (ALLOWED_BUTTON_SHAPES.has(d.button_shape) ? d.button_shape : 'ROUNDED') as ButtonShape,
      buttonStyle: (ALLOWED_BUTTON_STYLES.has(d.button_style) ? d.button_style : 'SOLID') as ButtonStyle,
      buttonAnimation: (ALLOWED_BUTTON_ANIMATIONS.has(d.button_animation) ? d.button_animation : 'MAGNETIC_LIFT') as ButtonAnimation,
      buttonHoverBg: d.button_hover_bg || DEFAULT_THEME.buttonHoverBg,
      buttonHoverText: d.button_hover_text || DEFAULT_THEME.buttonHoverText,
      buttonFocusRing: d.button_focus_ring || accentPrimary,
      cardHoverBg: d.card_hover_bg || DEFAULT_THEME.cardHoverBg,
      cardHoverBorder: d.card_hover_border || accentPrimary,
      cardFocusRing: d.card_focus_ring || accentSecondary,
      elementHoverColor: d.element_hover_color || DEFAULT_THEME.elementHoverColor,
      elementFocusRing: d.element_focus_ring || accentPrimary,
      borderColor: d.border_color || DEFAULT_THEME.borderColor,
      particleShape: d.particle_shape || DEFAULT_THEME.particleShape,
      particleDensity: d.particle_density ?? DEFAULT_THEME.particleDensity,
      particleSpeed: d.particle_speed ?? DEFAULT_THEME.particleSpeed,
      particleColor: d.particle_color || DEFAULT_THEME.particleColor,
      particleShadow: d.particle_shadow || DEFAULT_THEME.particleShadow,
      cardStyle: d.card_style || DEFAULT_THEME.cardStyle,
      backgroundPattern: d.background_pattern || DEFAULT_THEME.backgroundPattern,
      fontPreset: fontHeading,
      animationPreset: d.animation_preset || DEFAULT_THEME.animationPreset,
      imageFilter: d.image_filter || DEFAULT_THEME.imageFilter,
      customCss: '',
      sectionThemes: d.section_themes || {},
      eventId: d.event_id || null,
      eventTitle: d.event_title || null,
    };
  };

  const applyThemeToDOM = (cfg: ThemeConfig) => {
    if (typeof window === 'undefined') return;

    const root = document.documentElement;
    const accentHex = isValidHexColor(cfg.accentPrimary) ? cfg.accentPrimary! : (isValidHexColor(cfg.primaryColor) ? cfg.primaryColor : '#E5A93B');
    const secondaryHex = isValidHexColor(cfg.accentSecondary) ? cfg.accentSecondary! : (isValidHexColor(cfg.secondaryColor) ? cfg.secondaryColor : '#22A6B7');
    const bgPrimaryHex = isValidHexColor(cfg.bgPrimary) ? cfg.bgPrimary! : (isValidHexColor(cfg.backgroundStart) ? cfg.backgroundStart : '#080C0A');
    const bgSurfaceHex = isValidHexColor(cfg.bgSurface) ? cfg.bgSurface! : (isValidHexColor(cfg.cardBackground) ? cfg.cardBackground : '#0C0F0D');
    const textPrimaryHex = isValidHexColor(cfg.textPrimary) ? cfg.textPrimary! : (isValidHexColor(cfg.textColor) ? cfg.textColor : '#F4F6F0');
    const textMutedHex = isValidHexColor(cfg.textMuted) ? cfg.textMuted! : '#9CA3AF';
    const accentHoverHex = isValidHexColor(cfg.buttonHoverBg) ? cfg.buttonHoverBg! : '#FFC048';

    const primaryRgb = hexToRgbChannels(accentHex, '229 169 59');
    const secondaryRgb = hexToRgbChannels(secondaryHex, '34 166 179');
    const accentRgb = hexToRgbChannels(cfg.accentColor, '159 43 0');
    const bgStartRgb = hexToRgbChannels(bgPrimaryHex, '8 12 10');
    const bgEndRgb = hexToRgbChannels(cfg.backgroundEnd || bgPrimaryHex, '4 6 5');
    const cardRgb = hexToRgbChannels(bgSurfaceHex, '12 15 13');
    const textRgb = hexToRgbChannels(textPrimaryHex, '244 246 240');

    // PaaS Semantic Design Tokens
    root.style.setProperty('--color-bg-primary', bgPrimaryHex);
    root.style.setProperty('--color-bg-surface', bgSurfaceHex);
    root.style.setProperty('--color-text-primary', textPrimaryHex);
    root.style.setProperty('--color-text-muted', textMutedHex);
    root.style.setProperty('--color-accent', accentHex);
    root.style.setProperty('--color-accent-hover', accentHoverHex);
    root.style.setProperty('--color-accent-secondary', secondaryHex);

    // Canonical RGB Channels for Tailwind CSS v3 & Alpha Modifiers
    root.style.setProperty('--color-primary-rgb', primaryRgb);
    root.style.setProperty('--color-secondary-rgb', secondaryRgb);
    root.style.setProperty('--color-accent-rgb', accentRgb);
    root.style.setProperty('--color-honey-rgb', primaryRgb);
    root.style.setProperty('--color-purple-rgb', '139 92 246');
    root.style.setProperty('--color-bg-start-rgb', bgStartRgb);
    root.style.setProperty('--color-bg-end-rgb', bgEndRgb);
    root.style.setProperty('--color-card-rgb', cardRgb);
    root.style.setProperty('--color-text-rgb', textRgb);

    // Direct CSS Variables & Legacy Bridges
    root.style.setProperty('--amber-primary-hex', accentHex);
    root.style.setProperty('--amber-primary', primaryRgb);
    root.style.setProperty('--sky-accent', secondaryRgb);
    root.style.setProperty('--foreground-rgb', textRgb);
    root.style.setProperty('--primary-color', accentHex);
    root.style.setProperty('--secondary-color', secondaryHex);
    root.style.setProperty('--background-start', bgPrimaryHex);
    root.style.setProperty('--background-end', cfg.backgroundEnd || bgPrimaryHex);
    root.style.setProperty('--accent-color', cfg.accentColor || accentHex);
    root.style.setProperty('--card-bg', bgSurfaceHex);
    root.style.setProperty('--text-color', textPrimaryHex);
    root.style.setProperty('--heading-color', cfg.headingColor || accentHex);
    root.style.setProperty('--subtitle-color', cfg.subtitleColor || textMutedHex);
    root.style.setProperty('--button-bg', cfg.buttonBg || accentHex);
    root.style.setProperty('--button-text', cfg.buttonText || bgPrimaryHex);

    // Unified PaaS Button Engine Tokens
    const btnBgHex = isValidHexColor(cfg.buttonBg) ? cfg.buttonBg! : accentHex;
    const btnBgEndHex = isValidHexColor(cfg.buttonBgEnd) ? cfg.buttonBgEnd! : secondaryHex;
    const btnTextHex = isValidHexColor(cfg.buttonText)
      ? cfg.buttonText!
      : getAccessibleTextColor(btnBgHex, bgPrimaryHex);
    const btnBgRgb = hexToRgbChannels(btnBgHex, primaryRgb);
    const btnShape = cfg.buttonShape || 'ROUNDED';
    const btnStyle = cfg.buttonStyle || 'SOLID';
    const btnAnim = cfg.buttonAnimation || 'MAGNETIC_LIFT';

    let btnRadius = '12px';
    if (btnShape === 'PILL') btnRadius = '9999px';
    else if (btnShape === 'SOFT') btnRadius = '6px';
    else if (btnShape === 'SHARP') btnRadius = '2px';
    else if (btnShape === 'CHAMFERED') btnRadius = '0px';

    root.style.setProperty('--btn-bg', btnBgHex);
    root.style.setProperty('--btn-bg-end', btnBgEndHex);
    root.style.setProperty('--btn-bg-rgb', btnBgRgb);
    root.style.setProperty('--btn-text', btnTextHex);
    root.style.setProperty('--btn-radius', btnRadius);
    root.style.setProperty('--btn-border', btnBgHex);
    root.style.setProperty('--btn-glow', `rgb(${btnBgRgb} / 0.45)`);
    root.setAttribute('data-btn-shape', btnShape);
    root.setAttribute('data-btn-style', btnStyle);
    root.setAttribute('data-btn-anim', btnAnim);
    root.style.setProperty('--button-hover-bg', accentHoverHex);
    root.style.setProperty('--button-hover-text', cfg.buttonHoverText || '#080C0A');
    root.style.setProperty('--button-focus-ring', cfg.buttonFocusRing || accentHex);
    root.style.setProperty('--card-hover-bg', cfg.cardHoverBg || '#121714');
    root.style.setProperty('--card-hover-border', cfg.cardHoverBorder || accentHex);
    root.style.setProperty('--card-focus-ring', cfg.cardFocusRing || secondaryHex);
    root.style.setProperty('--element-hover-color', cfg.elementHoverColor || accentHoverHex);
    root.style.setProperty('--element-focus-ring', cfg.elementFocusRing || accentHex);
    root.style.setProperty('--border-color', cfg.borderColor || `rgb(${primaryRgb} / 0.25)`);

    // Geometry & Radius Tokens
    const radiusScale = cfg.borderRadiusScale || 'soft';
    let cardRadius = '1.25rem';
    let buttonRadius = '0.75rem';
    if (radiusScale === 'sharp') {
      cardRadius = '4px';
      buttonRadius = '4px';
    } else if (radiusScale === 'modern') {
      cardRadius = '12px';
      buttonRadius = '12px';
    } else if (radiusScale === 'soft') {
      cardRadius = '20px';
      buttonRadius = '16px';
    } else if (radiusScale === 'pill') {
      cardRadius = '28px';
      buttonRadius = '9999px';
    } else if (cfg.cardStyle === 'rounded-none') {
      cardRadius = '0rem';
    } else if (cfg.cardStyle === 'rounded-lg') {
      cardRadius = '0.5rem';
    } else if (cfg.cardStyle === 'rounded-full') {
      cardRadius = '2rem';
    }
    root.style.setProperty('--radius-card', cardRadius);
    root.style.setProperty('--radius-button', buttonRadius);
    root.style.setProperty('--theme-card-radius', cardRadius);

    // Surface Blur & Opacity Tokens
    const surfaceStyle = cfg.surfaceStyle || 'glass_subtle';
    let surfaceBlur = '12px';
    let surfaceOpacity = '0.82';
    if (surfaceStyle === 'solid') {
      surfaceBlur = '0px';
      surfaceOpacity = '1';
    } else if (surfaceStyle === 'glass_deep') {
      surfaceBlur = '24px';
      surfaceOpacity = '0.62';
    }
    root.style.setProperty('--surface-blur', surfaceBlur);
    root.style.setProperty('--surface-opacity', surfaceOpacity);
    root.setAttribute('data-surface-style', surfaceStyle);
    root.setAttribute('data-button-variant', cfg.buttonVariant || 'solid');

    // Font Heading & Body Tokens
    const headingKey = cfg.fontHeading || cfg.fontPreset || 'cormorant';
    let fontHeadingStack = "'Cormorant Garamond', Georgia, serif";
    if (headingKey === 'outfit') fontHeadingStack = "'Outfit', 'Inter', sans-serif";
    else if (headingKey === 'cinzel') fontHeadingStack = "'Cinzel', Georgia, serif";
    else if (headingKey === 'syne') fontHeadingStack = "'Syne', sans-serif";

    const bodyKey = cfg.fontBody || 'outfit';
    let fontBodyStack = "'Outfit', 'Inter', sans-serif";
    if (bodyKey === 'inter') fontBodyStack = "'Inter', sans-serif";
    else if (bodyKey === 'dm-sans') fontBodyStack = "'DM Sans', 'Inter', sans-serif";
    else if (bodyKey === 'plus-jakarta') fontBodyStack = "'Plus Jakarta Sans', 'Inter', sans-serif";

    root.style.setProperty('--font-heading', fontHeadingStack);
    root.style.setProperty('--font-body', fontBodyStack);
    root.style.setProperty('--theme-heading-font', fontHeadingStack);

    // Inyección de Propiedades Avanzadas (Sanitizadas)
    root.style.setProperty('--theme-bg-gradient', sanitizeCssProperty(cfg.backgroundGradient, ''));
    root.style.setProperty('--theme-box-shadow', sanitizeCssProperty(cfg.cardBoxShadow, ''));
    root.style.setProperty('--theme-border-width', sanitizeCssProperty(cfg.borderWidth, '1px'));
    root.style.setProperty('--theme-border-opacity', String(cfg.borderOpacity ?? 0.25));
    root.style.setProperty('--theme-border-style', sanitizeCssProperty(cfg.borderStylePreset, 'solid'));

    // Particle CSS variables
    root.style.setProperty('--particle-density', String(cfg.particleDensity ?? 65));
    root.style.setProperty('--particle-speed', String(cfg.particleSpeed ?? 1.0));
    root.style.setProperty('--particle-color', cfg.particleColor || accentHex);
    root.style.setProperty('--particle-shadow', cfg.particleShadow || cfg.particleColor || accentHex);

    // Data attributes for layout selectors & animations
    root.setAttribute('data-theme-pattern', cfg.backgroundPattern || 'stars');
    root.setAttribute('data-theme-shape', cfg.particleShape || 'moon');
    root.setAttribute('data-theme-card-style', cfg.cardStyle || 'rounded-2xl');
    root.setAttribute('data-theme-animation', cfg.animationPreset || 'none');
    root.setAttribute('data-theme-image-filter', cfg.imageFilter || 'none');
    root.setAttribute('data-theme-mode', cfg.themeMode || 'global');
    root.setAttribute('data-theme-preset', cfg.presetName || 'ambar-imperial');
    const bgLum = getRelativeLuminance(bgPrimaryHex);
    root.setAttribute('data-theme-scheme', bgLum !== null && bgLum > 0.35 ? 'light' : 'dark');

    // Dynamic Favicon update (HTTPS or safe relative path only)
    if (cfg.faviconUrl && isSafeAssetUrl(cfg.faviconUrl)) {
      const iconLink = document.querySelector("link[rel='icon']") as HTMLLinkElement | null;
      if (iconLink && iconLink.getAttribute('href') !== cfg.faviconUrl) {
        iconLink.setAttribute('href', cfg.faviconUrl);
      }
    }

    // Smooth CSS Transition Injection (Static, zero user-authored CSS)
    let baseTransitionTag = document.getElementById('ms-ambar-theme-transition-css');
    if (!baseTransitionTag) {
      baseTransitionTag = document.createElement('style');
      baseTransitionTag.id = 'ms-ambar-theme-transition-css';
      document.head.appendChild(baseTransitionTag);
    }
    baseTransitionTag.textContent = `
      :root, section[data-section-key], .themed-card, .themed-button {
        transition: background-color 0.25s ease, color 0.25s ease, border-color 0.25s ease, box-shadow 0.25s ease, border-radius 0.25s ease;
      }
    `;

    // Synchronize legacy theme session storage key
    try {
      localStorage.setItem('theme', 'dark');
    } catch {
      // Ignore storage access errors in restricted contexts
    }
  };

  const persistPublishedThemeSnapshot = (cfg: ThemeConfig) => {
    if (typeof window === 'undefined') return;
    try {
      localStorage.setItem(LOCAL_STORAGE_PUBLISHED_KEY, JSON.stringify({
        bgPrimary: cfg.bgPrimary || cfg.backgroundStart,
        bgSurface: cfg.bgSurface || cfg.cardBackground,
        textPrimary: cfg.textPrimary || cfg.textColor,
        textMuted: cfg.textMuted || '#9CA3AF',
        accentPrimary: cfg.accentPrimary || cfg.primaryColor,
        accentSecondary: cfg.accentSecondary || cfg.secondaryColor,
        buttonHoverBg: cfg.buttonHoverBg || '#FFC048',
        borderRadiusScale: cfg.borderRadiusScale || 'soft',
        surfaceStyle: cfg.surfaceStyle || 'glass_subtle',
        fontHeading: cfg.fontHeading || cfg.fontPreset || 'cormorant',
        fontBody: cfg.fontBody || 'outfit',
      }));
    } catch {
      // Ignore storage quota errors
    }
  };

  const isMountedRef = useRef(true);

  useEffect(() => {
    isMountedRef.current = true;
    return () => {
      isMountedRef.current = false;
    };
  }, []);

  const fetchThemeForEvent = async (eventId?: number | string) => {
    try {
      if (isMountedRef.current) setLoading(true);
      const apiUrl = getApiUrl();
      let res;
      if (eventId) {
        res = await axios.get(`${apiUrl}/tickets/theme/active/?event_id=${eventId}`);
      } else {
        try {
          res = await axios.get(`${apiUrl}/theme/current/`);
        } catch {
          res = await axios.get(`${apiUrl}/tickets/theme/active/`);
        }
      }
      if (!isMountedRef.current) return;

      const finalTheme = res?.data && Object.keys(res.data).length > 0
        ? mapServerResponseToThemeConfig(res.data)
        : DEFAULT_THEME;

      if (isMountedRef.current) {
        setServerTheme(finalTheme);
        let activeTheme = finalTheme;

        // If admin is actively using Live Overlay Editor, restore their unpublished draft across page navigations
        if (typeof window !== 'undefined' && !eventId) {
          const isEditorActive =
            window.location.search.includes('theme_editor=1') ||
            sessionStorage.getItem(SESSION_STORAGE_EDITOR_FLAG) === '1';
          if (isEditorActive) {
            try {
              const rawDraft = sessionStorage.getItem(SESSION_STORAGE_DRAFT_KEY);
              if (rawDraft) {
                activeTheme = { ...finalTheme, ...JSON.parse(rawDraft) };
              }
            } catch {
              // Ignore malformed draft
            }
          }
        }

        setTheme(activeTheme);
        applyThemeToDOM(activeTheme);
        if (!eventId) persistPublishedThemeSnapshot(finalTheme);
      }
    } catch (err) {
      if (!isMountedRef.current) return;
      console.warn('[EventThemeContext] Failed to load theme from backend, applying defaults:', err);
      setServerTheme(DEFAULT_THEME);
      setTheme(DEFAULT_THEME);
      applyThemeToDOM(DEFAULT_THEME);
    } finally {
      if (isMountedRef.current) setLoading(false);
    }
  };

  const setThemeOverride = (override: Partial<ThemeConfig>) => {
    setTheme(prev => {
      const updated = { ...prev, ...override };
      applyThemeToDOM(updated);
      if (typeof window !== 'undefined') {
        const isEditorActive =
          window.location.search.includes('theme_editor=1') ||
          sessionStorage.getItem(SESSION_STORAGE_EDITOR_FLAG) === '1';
        if (isEditorActive) {
          try {
            sessionStorage.setItem(SESSION_STORAGE_DRAFT_KEY, JSON.stringify(updated));
          } catch {
            // Ignore storage quota errors
          }
        }
      }
      return updated;
    });
  };

  const commitPublishedTheme = (saved: Partial<ThemeConfig>) => {
    const mapped = (saved as any).bg_primary || (saved as any).accent_primary || (saved as any).primary_color
      ? mapServerResponseToThemeConfig(saved)
      : { ...theme, ...saved };
    if (typeof window !== 'undefined') {
      try {
        sessionStorage.removeItem(SESSION_STORAGE_DRAFT_KEY);
      } catch {
        // Ignore
      }
    }
    setServerTheme(mapped);
    setTheme(mapped);
    applyThemeToDOM(mapped);
    persistPublishedThemeSnapshot(mapped);
  };

  const discardDraftChanges = () => {
    if (typeof window !== 'undefined') {
      try {
        sessionStorage.removeItem(SESSION_STORAGE_DRAFT_KEY);
      } catch {
        // Ignore
      }
    }
    setTheme(serverTheme);
    applyThemeToDOM(serverTheme);
  };

  const resetThemeToDefaults = () => {
    setServerTheme(DEFAULT_THEME);
    setTheme(DEFAULT_THEME);
    applyThemeToDOM(DEFAULT_THEME);
    persistPublishedThemeSnapshot(DEFAULT_THEME);
  };

  const clearSectionOverrides = () => {
    setThemeOverride({
      themeMode: 'global',
      sectionThemes: {},
    });
  };

  const getSectionTheme = (sectionKey: string): SectionThemeSpec => {
    // Edgecase resolution: In Global mode, ignore section overrides so styles never collide!
    if (theme.themeMode === 'global') {
      return {};
    }

    const sec = theme.sectionThemes?.[sectionKey] || {};
    return {
      heading_color: sec.heading_color || theme.headingColor || theme.primaryColor,
      text_color: sec.text_color || theme.textColor,
      subtitle_color: sec.subtitle_color || theme.subtitleColor || theme.textColor,
      accent_color: sec.accent_color || theme.accentColor || theme.primaryColor,
      bg_gradient: sec.bg_gradient || theme.backgroundGradient,
      card_bg: sec.card_bg || theme.cardBackground,
      card_box_shadow: sec.card_box_shadow || theme.cardBoxShadow,
      border_color: sec.border_color || theme.borderColor,
      border_width: sec.border_width || theme.borderWidth,
      border_opacity: sec.border_opacity ?? theme.borderOpacity,
      border_style_preset: sec.border_style_preset || theme.borderStylePreset,
      button_bg: sec.button_bg || theme.buttonBg || theme.primaryColor,
      button_text: sec.button_text || theme.buttonText,
      button_hover_bg: sec.button_hover_bg || theme.buttonHoverBg || '#FFC048',
      button_hover_text: sec.button_hover_text || theme.buttonHoverText || '#080c0a',
      button_focus_ring: sec.button_focus_ring || theme.buttonFocusRing || theme.primaryColor,
      card_hover_bg: sec.card_hover_bg || theme.cardHoverBg || '#121714',
      card_hover_border: sec.card_hover_border || theme.cardHoverBorder || theme.primaryColor,
      card_focus_ring: sec.card_focus_ring || theme.cardFocusRing || theme.secondaryColor,
      element_hover_color: sec.element_hover_color || theme.elementHoverColor || '#FFC048',
      element_focus_ring: sec.element_focus_ring || theme.elementFocusRing || theme.primaryColor,
      particle_shape: sec.particle_shape || theme.particleShape,
      particle_density: sec.particle_density ?? theme.particleDensity,
      particle_speed: sec.particle_speed ?? theme.particleSpeed,
      particle_color: sec.particle_color || theme.particleColor,
      particle_shadow: sec.particle_shadow || theme.particleShadow,
      card_style: sec.card_style || theme.cardStyle,
      animation_preset: sec.animation_preset || theme.animationPreset,
      image_filter: sec.image_filter || theme.imageFilter,
      custom_css: sec.custom_css || '',
    };
  };

  useEffect(() => {
    fetchThemeForEvent();
  }, []);

  // Origin-verified & schema-validated postMessage listener for Dashboard real-page iframe live preview (?theme_preview=1)
  useEffect(() => {
    if (typeof window === 'undefined') return;
    const handleMessage = (event: MessageEvent) => {
      if (event.origin !== window.location.origin) return;
      if (event.data?.type === 'MS_AMBAR_THEME_PREVIEW_SYNC' && event.data?.payload) {
        const sanitized = sanitizePreviewPayload(event.data.payload);
        if (!sanitized) return;
        setTheme(prev => {
          const updated = { ...prev, ...sanitized };
          applyThemeToDOM(updated);
          return updated;
        });
      }
    };
    window.addEventListener('message', handleMessage);
    return () => window.removeEventListener('message', handleMessage);
  }, []);

  return (
    <EventThemeContext.Provider value={{ 
      theme, 
      serverTheme,
      loading, 
      setThemeOverride, 
      commitPublishedTheme,
      discardDraftChanges,
      fetchThemeForEvent, 
      getSectionTheme,
      resetThemeToDefaults,
      clearSectionOverrides 
    }}>
      {children}
    </EventThemeContext.Provider>
  );
};

/**
 * Hook personalizado para inyección declarativa y aislada de temas por sección (CSS Scope Prefixing & Zero-Flicker Strategy).
 * @param sectionKey Identificador único de la sección (ej. 'gallery_grid', 'hero', 'biography')
 */
export const useSectionTheme = (sectionKey: string) => {
  const { theme, loading } = useEventTheme();

  return React.useMemo(() => {
    const sec = theme.sectionThemes?.[sectionKey] || {};

    // Resolución de Fallbacks Normalizados
    const bgColor = sec.bg_color || sec.card_bg || theme.backgroundStart;
    const bgGradient = sanitizeCssProperty(sec.bg_gradient || theme.backgroundGradient, '');
    const headingColor = sec.heading_color || theme.headingColor || theme.primaryColor;
    const textColor = sec.text_color || theme.textColor;
    const subtitleColor = sec.subtitle_color || theme.subtitleColor || theme.textColor;
    const accentColor = sec.accent_color || theme.accentColor || theme.primaryColor;
    const cardBg = sec.card_bg || theme.cardBackground;
    const cardBoxShadow = sanitizeCssProperty(sec.card_box_shadow || theme.cardBoxShadow, '');
    const borderColor = sec.border_color || theme.borderColor;
    const borderWidth = sanitizeCssProperty(sec.border_width || theme.borderWidth, '1px');
    const borderOpacity = sec.border_opacity ?? theme.borderOpacity ?? 0.25;
    const borderStylePreset = sanitizeCssProperty(sec.border_style_preset || theme.borderStylePreset, 'solid');
    const buttonBg = sec.button_bg || theme.buttonBg || theme.primaryColor;
    const buttonText = sec.button_text || theme.buttonText || theme.backgroundStart;

    // Scope Prefixed CSS Variables
    const primaryRgb = hexToRgbChannels(accentColor || headingColor || theme.primaryColor, '229 169 59');
    const textRgb = hexToRgbChannels(textColor, '244 246 240');
    const cardRgb = hexToRgbChannels(cardBg, '12 15 13');

    const style = {
      backgroundColor: bgColor,
      backgroundImage: bgGradient || undefined,
      boxShadow: cardBoxShadow || undefined,
      color: textColor,
      borderColor: borderColor,
      borderWidth: borderWidth,
      borderStyle: borderStylePreset === 'glass' ? 'solid' : borderStylePreset,
      [`--sec-${sectionKey}-bg`]: bgColor,
      [`--sec-${sectionKey}-gradient`]: bgGradient,
      [`--sec-${sectionKey}-heading`]: headingColor,
      [`--sec-${sectionKey}-text`]: textColor,
      [`--sec-${sectionKey}-subtitle`]: subtitleColor,
      [`--sec-${sectionKey}-accent`]: accentColor,
      [`--sec-${sectionKey}-card-bg`]: cardBg,
      [`--sec-${sectionKey}-shadow`]: cardBoxShadow,
      [`--sec-${sectionKey}-border`]: borderColor,
      [`--sec-${sectionKey}-border-width`]: borderWidth,
      [`--sec-${sectionKey}-border-opacity`]: String(borderOpacity),
      [`--sec-${sectionKey}-border-style`]: borderStylePreset,
      [`--sec-${sectionKey}-button-bg`]: buttonBg,
      [`--sec-${sectionKey}-button-text`]: buttonText,
      [`--sec-${sectionKey}-primary-rgb`]: primaryRgb,
      [`--sec-${sectionKey}-text-rgb`]: textRgb,
      [`--sec-${sectionKey}-card-rgb`]: cardRgb,
    } as React.CSSProperties;

    return {
      style,
      bgColor,
      bgGradient,
      headingColor,
      textColor,
      subtitleColor,
      accentColor,
      cardBg,
      cardBoxShadow,
      borderColor,
      borderWidth,
      borderOpacity,
      borderStylePreset,
      buttonBg,
      buttonText,
      spec: sec,
      rawTheme: theme,
      loading
    };
  }, [theme, sectionKey, loading]);
};

