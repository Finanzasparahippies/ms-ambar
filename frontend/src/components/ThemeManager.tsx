/**
 * @file ThemeManager.tsx
 * @description Estudio Visual de Marca y Apariencia PaaS para Ms Ambar.
 * Incluye Presets Ejecutivos, Tokens Semánticos, Verificador WCAG AA/AAA en vivo,
 * Selector Contextual de Página/Sección y Vista Previa Multi-Pantalla (Landing / Internas / Móvil 390px).
 */

import React, { useEffect, useState, useRef, useCallback, useMemo } from 'react';
import { useRouter } from 'next/router';
import axios from 'axios';
import {
  useEventTheme,
  SectionThemeSpec,
  BorderRadiusScale,
  SurfaceStyle,
  ButtonVariant,
  ButtonShape,
  ButtonStyle,
  ButtonAnimation,
  EXECUTIVE_PRESETS,
  ExecutivePreset,
  isValidHexColor,
  isSafeAssetUrl,
} from '../context/EventThemeContext';
import {
  Sparkles,
  Check,
  RefreshCw,
  Eye,
  Sliders,
  Type,
  Paintbrush,
  Compass,
  AlertTriangle,
  ShieldCheck,
  Smartphone,
  Monitor,
  FileText,
  RotateCcw,
  Undo2,
  Image as ImageIcon,
  Shapes,
  ExternalLink,
} from 'lucide-react';
import { showToast } from '../lib/notifications';
import { getApiUrl, getAccessibleTextColor, getContrastRatio, getWcagLevel } from '../lib/utils';

const SHAPE_OPTIONS = [
  { id: 'moon', label: 'Media Luna', icon: '🌙' },
  { id: 'circle', label: 'Círculo / Mundo', icon: '🌐' },
  { id: 'cactus', label: 'Cactus / Desierto', icon: '🌵' },
  { id: 'star', label: 'Estrella', icon: '⭐' },
  { id: 'triangle', label: 'Triángulo Místico', icon: '🔺' },
  { id: 'polygon', label: 'Polígono Geométrico', icon: '⬟' },
  { id: 'infinity', label: 'Infinito', icon: '♾️' },
  { id: 'hexagon', label: 'Hexágono Futuro', icon: '⬡' },
  { id: 'sun', label: 'Sol Radiante', icon: '☀️' },
  { id: 'wave', label: 'Ondas Fluídas', icon: '🌊' },
  { id: 'spiral', label: 'Espiral Mística', icon: '🌀' },
  { id: 'music', label: 'Nota Musical', icon: '🎵' },
  { id: 'eye', label: 'Ojo de Visión', icon: '👁️' },
  { id: 'love', label: 'Corazón Sagrado', icon: '❤️' },
  { id: 'bee', label: 'Abeja / Colmena', icon: '🐝' },
  { id: 'eclipse', label: 'Eclipse Sombra', icon: '🌒' },
  { id: 'none', label: 'Partículas Libres', icon: '✨' },
];

const FONT_HEADING_OPTIONS = [
  { id: 'cormorant', label: 'Cormorant Garamond (Elegante & Místico)' },
  { id: 'outfit', label: 'Outfit (Moderno & Tecnológico)' },
  { id: 'cinzel', label: 'Cinzel (Editorial & Lujo)' },
  { id: 'syne', label: 'Syne (Vanguardista & Artístico)' },
];

const FONT_BODY_OPTIONS = [
  { id: 'outfit', label: 'Outfit (Moderno & Limpio)' },
  { id: 'inter', label: 'Inter (UI Precisa)' },
  { id: 'dm-sans', label: 'DM Sans (Editorial Geométrico)' },
  { id: 'plus-jakarta', label: 'Plus Jakarta Sans (Contemporáneo)' },
];

const RADIUS_SCALE_OPTIONS: { id: BorderRadiusScale; label: string; previewPx: string }[] = [
  { id: 'sharp', label: 'Agudo (4px)', previewPx: '4px' },
  { id: 'modern', label: 'Moderno (12px)', previewPx: '12px' },
  { id: 'soft', label: 'Suave (20px)', previewPx: '20px' },
  { id: 'pill', label: 'Pill', previewPx: '9999px' },
];

const SURFACE_STYLE_OPTIONS: { id: SurfaceStyle; label: string; desc: string }[] = [
  { id: 'solid', label: 'Sólido', desc: 'Sin desenfoque, contraste máximo' },
  { id: 'glass_subtle', label: 'Glass Sutil', desc: 'Blur 12px equilibrado' },
  { id: 'glass_deep', label: 'Glass Profundo', desc: 'Blur 24px atmosférico' },
];

const BUTTON_VARIANT_OPTIONS: { id: ButtonVariant; label: string }[] = [
  { id: 'solid', label: 'Sólido' },
  { id: 'gradient', label: 'Degradado' },
  { id: 'outline', label: 'Contorno' },
];

const PAGE_ROUTES = [
  {
    path: '/',
    name: 'Landing Page (Inicio)',
    sections: [
      { id: 'hero', label: 'Hero Principal (Portada)', icon: '🌟' },
      { id: 'biography', label: 'Biografía & Cantautora', icon: '📜' },
      { id: 'events_grid', label: 'Próximos Conciertos & Boletos', icon: '🎫' },
      { id: 'contact_section', label: 'Club de Fans & Newsletter', icon: '💌' },
      { id: 'tarot_experience', label: 'Experiencia Tarot & Mística', icon: '🔮' },
      { id: 'tour_timeline', label: 'Línea de Tiempo de Gira', icon: '🗓️' },
      { id: 'vip_experience', label: 'Experiencia VIP Meet & Greet', icon: '👑' },
      { id: 'navbar', label: 'Navegación (Header Global)', icon: '🧭' },
      { id: 'footer', label: 'Pie de Página (Footer Global)', icon: '⚓' },
    ],
  },
  {
    path: '/galeria',
    name: 'Galería de Luz Multimedia',
    sections: [
      { id: 'gallery_header', label: 'Encabezado de Galería', icon: '📷' },
      { id: 'gallery_grid', label: 'Grilla Masonry Multimedia', icon: '🖼️' },
      { id: 'gallery_lightbox', label: 'Visor Lightbox Polimórfico', icon: '🔍' },
      { id: 'navbar', label: 'Navegación (Header Global)', icon: '🧭' },
      { id: 'footer', label: 'Pie de Página (Footer Global)', icon: '⚓' },
    ],
  },
  {
    path: '/biography',
    name: 'Biografía Editorial',
    sections: [
      { id: 'biography', label: 'Sección Principal Biografía', icon: '📜' },
      { id: 'navbar', label: 'Navegación (Header Global)', icon: '🧭' },
      { id: 'footer', label: 'Pie de Página (Footer Global)', icon: '⚓' },
    ],
  },
  {
    path: '/ambar-te-escribe',
    name: 'Ambar te Escribe (Cartas & Crónicas)',
    sections: [
      { id: 'ambar_te_escribe', label: 'Contenido Cartas & Escritos', icon: '✍️' },
      { id: 'navbar', label: 'Navegación (Header Global)', icon: '🧭' },
      { id: 'footer', label: 'Pie de Página (Footer Global)', icon: '⚓' },
    ],
  },
  {
    path: '/blog',
    name: 'Blog & Novedades',
    sections: [
      { id: 'blog_section', label: 'Grilla de Artículos & Posts', icon: '📰' },
      { id: 'navbar', label: 'Navegación (Header Global)', icon: '🧭' },
      { id: 'footer', label: 'Pie de Página (Footer Global)', icon: '⚓' },
    ],
  },
  {
    path: '/comprar-boletos',
    name: 'Página de Compra & Taquilla',
    sections: [
      { id: 'tickets_page', label: 'Encabezado & Lista de Eventos', icon: '🎟️' },
      { id: 'seating_map', label: 'Mapa Interactivo de Asientos', icon: '🗺️' },
      { id: 'checkout_modal', label: 'Modal de Checkout & Pagos', icon: '💳' },
      { id: 'navbar', label: 'Navegación (Header Global)', icon: '🧭' },
      { id: 'footer', label: 'Pie de Página (Footer Global)', icon: '⚓' },
    ],
  },
  {
    path: '/contacto',
    name: 'Contacto & Prensa',
    sections: [
      { id: 'contact_section', label: 'Formulario de Contacto & Booking', icon: '✉️' },
      { id: 'navbar', label: 'Navegación (Header Global)', icon: '🧭' },
      { id: 'footer', label: 'Pie de Página (Footer Global)', icon: '⚓' },
    ],
  },
  {
    path: '/entretenimiento',
    name: 'Entretenimiento Interactivo',
    sections: [
      { id: 'entretenimiento', label: 'Sección Mística & Juegos', icon: '🎮' },
      { id: 'navbar', label: 'Navegación (Header Global)', icon: '🧭' },
      { id: 'footer', label: 'Pie de Página (Footer Global)', icon: '⚓' },
    ],
  },
  {
    path: '/musica',
    name: 'Música & Discografía',
    sections: [
      { id: 'musica', label: 'Reproductor & Álbumes', icon: '🎧' },
      { id: 'navbar', label: 'Navegación (Header Global)', icon: '🧭' },
      { id: 'footer', label: 'Pie de Página (Footer Global)', icon: '⚓' },
    ],
  },
  {
    path: '/tienda',
    name: 'Tienda Oficial & Merch',
    sections: [
      { id: 'tienda', label: 'Catálogo de Productos & Merchandising', icon: '🛍️' },
      { id: 'navbar', label: 'Navegación (Header Global)', icon: '🧭' },
      { id: 'footer', label: 'Pie de Página (Footer Global)', icon: '⚓' },
    ],
  },
  {
    path: '/tour',
    name: 'Gira & Fechas de Conciertos',
    sections: [
      { id: 'tour_section', label: 'Calendario de Gira', icon: '🎤' },
      { id: 'navbar', label: 'Navegación (Header Global)', icon: '🧭' },
      { id: 'footer', label: 'Pie de Página (Footer Global)', icon: '⚓' },
    ],
  },
  {
    path: '/suscribirse',
    name: 'Club de Fans & Newsletter',
    sections: [
      { id: 'suscribirse', label: 'Formulario VIP & Suscripción', icon: '💌' },
      { id: 'navbar', label: 'Navegación (Header Global)', icon: '🧭' },
      { id: 'footer', label: 'Pie de Página (Footer Global)', icon: '⚓' },
    ],
  },
  {
    path: '/auth',
    name: 'Autenticación & Acceso',
    sections: [
      { id: 'auth_card', label: 'Tarjeta Login / Registro', icon: '🔐' },
      { id: 'navbar', label: 'Navegación (Header Global)', icon: '🧭' },
      { id: 'footer', label: 'Pie de Página (Footer Global)', icon: '⚓' },
    ],
  },
];

const ContrastBadge: React.FC<{ label: string; fg: string; bg: string }> = ({ label, fg, bg }) => {
  const ratio = getContrastRatio(fg, bg);
  const level = getWcagLevel(ratio);
  const isPass = level === 'AA' || level === 'AAA';

  return (
    <div
      className={`flex items-center justify-between px-3 py-2 rounded-xl border text-[11px] ${
        isPass
          ? 'bg-emerald-500/10 border-emerald-500/30 text-emerald-200'
          : 'bg-amber-500/15 border-amber-500/40 text-amber-200'
      }`}
    >
      <div className="flex items-center gap-2 min-w-0">
        {isPass ? (
          <ShieldCheck size={14} className="text-emerald-400 shrink-0" />
        ) : (
          <AlertTriangle size={14} className="text-amber-400 shrink-0" />
        )}
        <span className="truncate font-medium">{label}</span>
      </div>
      <span className="font-mono font-bold shrink-0 ml-2">
        {ratio > 0 ? `${ratio.toFixed(1)}:1` : '--'} • {level}
      </span>
    </div>
  );
};

export const ThemeManager: React.FC = () => {
  const router = useRouter();
  const {
    theme,
    serverTheme,
    setThemeOverride,
    commitPublishedTheme,
    discardDraftChanges,
    resetThemeToDefaults,
    clearSectionOverrides,
  } = useEventTheme();

  // Studio Navigation & Preview State
  const [selectedRoutePath, setSelectedRoutePath] = useState<string>('/');
  const [selectedSectionKey, setSelectedSectionKey] = useState<string>('hero');
  const [hoveredSectionKey, setHoveredSectionKey] = useState<string | null>(null);
  const [previewMode, setPreviewMode] = useState<'landing' | 'inner' | 'mobile'>('landing');
  const iframeRef = useRef<HTMLIFrameElement | null>(null);

  // PaaS Authoritative Tokens State
  const [presetName, setPresetName] = useState<string>('ambar-imperial');
  const [bgPrimary, setBgPrimary] = useState<string>('#080C0A');
  const [bgSurface, setBgSurface] = useState<string>('#0C0F0D');
  const [textPrimary, setTextPrimary] = useState<string>('#F4F6F0');
  const [textMuted, setTextMuted] = useState<string>('#9CA3AF');
  const [accentPrimary, setAccentPrimary] = useState<string>('#E5A93B');
  const [accentSecondary, setAccentSecondary] = useState<string>('#22A6B7');
  const [headingColor, setHeadingColor] = useState<string>('#E5A93B');
  const [fontHeading, setFontHeading] = useState<string>('cormorant');
  const [fontBody, setFontBody] = useState<string>('outfit');
  const [borderRadiusScale, setBorderRadiusScale] = useState<BorderRadiusScale>('soft');
  const [surfaceStyle, setSurfaceStyle] = useState<SurfaceStyle>('glass_subtle');
  const [buttonVariant, setButtonVariant] = useState<ButtonVariant>('solid');
  const [buttonBg, setButtonBg] = useState<string>('#E5A93B');
  const [buttonBgEnd, setButtonBgEnd] = useState<string>('#22A6B7');
  const [buttonText, setButtonText] = useState<string>('#080C0A');
  const [buttonShape, setButtonShape] = useState<ButtonShape>('ROUNDED');
  const [buttonStyle, setButtonStyle] = useState<ButtonStyle>('SOLID');
  const [buttonAnimation, setButtonAnimation] = useState<ButtonAnimation>('MAGNETIC_LIFT');
  const [logoUrl, setLogoUrl] = useState<string>('/logos/ms_ambar_logo_b.png');
  const [faviconUrl, setFaviconUrl] = useState<string>('/favicon.ico');

  // Contextual & Particle Tokens State
  const [themeMode, setThemeMode] = useState<'global' | 'section'>('global');
  const [particleShape, setParticleShape] = useState('moon');
  const [particleDensity, setParticleDensity] = useState(65);
  const [particleSpeed, setParticleSpeed] = useState(1.0);
  const [particleColor, setParticleColor] = useState('');
  const [particleShadow, setParticleShadow] = useState('');
  const [sectionThemes, setSectionThemes] = useState<Record<string, SectionThemeSpec>>({});

  const [saving, setSaving] = useState(false);
  const [isDirty, setIsDirty] = useState(false);
  const isInitializedRef = useRef(false);
  const debounceTimerRef = useRef<NodeJS.Timeout | null>(null);

  const hydrateFromConfig = useCallback((cfg: typeof theme) => {
    setPresetName(cfg.presetName || 'ambar-imperial');
    setBgPrimary(cfg.bgPrimary || cfg.backgroundStart || '#080C0A');
    setBgSurface(cfg.bgSurface || cfg.cardBackground || '#0C0F0D');
    setTextPrimary(cfg.textPrimary || cfg.textColor || '#F4F6F0');
    setTextMuted(cfg.textMuted || '#9CA3AF');
    setAccentPrimary(cfg.accentPrimary || cfg.primaryColor || '#E5A93B');
    setAccentSecondary(cfg.accentSecondary || cfg.secondaryColor || '#22A6B7');
    setHeadingColor(cfg.headingColor || cfg.accentPrimary || cfg.primaryColor || '#E5A93B');
    setFontHeading(cfg.fontHeading || cfg.fontPreset || 'cormorant');
    setFontBody(cfg.fontBody || 'outfit');
    setBorderRadiusScale(cfg.borderRadiusScale || 'soft');
    setSurfaceStyle(cfg.surfaceStyle || 'glass_subtle');
    setButtonVariant(cfg.buttonVariant || 'solid');
    setButtonBg(cfg.buttonBg || cfg.accentPrimary || '#E5A93B');
    setButtonBgEnd(cfg.buttonBgEnd || cfg.accentSecondary || '#22A6B7');
    setButtonText(cfg.buttonText || '#080C0A');
    setButtonShape(cfg.buttonShape || 'ROUNDED');
    setButtonStyle(cfg.buttonStyle || 'SOLID');
    setButtonAnimation(cfg.buttonAnimation || 'MAGNETIC_LIFT');
    setLogoUrl(cfg.logoUrl || '/logos/ms_ambar_logo_b.png');
    setFaviconUrl(cfg.faviconUrl || '/favicon.ico');
    setThemeMode(cfg.themeMode || 'global');
    setParticleShape(cfg.particleShape || 'moon');
    setParticleDensity(cfg.particleDensity ?? 65);
    setParticleSpeed(cfg.particleSpeed ?? 1.0);
    setParticleColor(cfg.particleColor || '');
    setParticleShadow(cfg.particleShadow || '');
    setSectionThemes(cfg.sectionThemes || {});
  }, []);

  useEffect(() => {
    if (serverTheme && !isInitializedRef.current) {
      isInitializedRef.current = true;
      hydrateFromConfig(serverTheme);
      setIsDirty(false);
    }
  }, [serverTheme, hydrateFromConfig]);

  // Real-time <16ms live preview sync
  useEffect(() => {
    if (!isInitializedRef.current) return;
    if (debounceTimerRef.current) clearTimeout(debounceTimerRef.current);

    debounceTimerRef.current = setTimeout(() => {
      setThemeOverride({
        presetName,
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
        logoUrl,
        faviconUrl,
        themeMode,
        primaryColor: accentPrimary,
        secondaryColor: accentSecondary,
        backgroundStart: bgPrimary,
        backgroundEnd: bgPrimary,
        cardBackground: bgSurface,
        textColor: textPrimary,
        headingColor,
        buttonBg,
        buttonBgEnd,
        buttonText,
        buttonShape,
        buttonStyle,
        buttonAnimation,
        fontPreset: fontHeading,
        particleShape,
        particleDensity,
        particleSpeed,
        particleColor,
        particleShadow,
        sectionThemes,
      });
    }, 12);

    return () => {
      if (debounceTimerRef.current) clearTimeout(debounceTimerRef.current);
    };
  }, [
    presetName, bgPrimary, bgSurface, textPrimary, textMuted, accentPrimary, accentSecondary,
    headingColor, fontHeading, fontBody, borderRadiusScale, surfaceStyle, buttonVariant,
    buttonBg, buttonBgEnd, buttonText, buttonShape, buttonStyle, buttonAnimation,
    logoUrl, faviconUrl, themeMode, particleShape, particleDensity, particleSpeed, particleColor,
    particleShadow, sectionThemes, setThemeOverride,
  ]);

  // Sync live draft to embedded real-page iframe via origin-verified postMessage
  const syncIframeTheme = useCallback(() => {
    if (typeof window === 'undefined' || !iframeRef.current?.contentWindow) return;
    iframeRef.current.contentWindow.postMessage(
      {
        type: 'MS_AMBAR_THEME_PREVIEW_SYNC',
        payload: theme,
      },
      window.location.origin
    );
  }, [theme]);

  useEffect(() => {
    syncIframeTheme();
  }, [syncIframeTheme]);

  const markDirty = () => setIsDirty(true);

  const currentRouteSpec = useMemo(
    () => PAGE_ROUTES.find(r => r.path === selectedRoutePath) || PAGE_ROUTES[0],
    [selectedRoutePath]
  );

  const applyExecutivePreset = (preset: ExecutivePreset) => {
    setPresetName(preset.id);
    setBgPrimary(preset.bgPrimary);
    setBgSurface(preset.bgSurface);
    setAccentPrimary(preset.accentPrimary);
    setAccentSecondary(preset.accentSecondary);
    setHeadingColor(preset.accentPrimary);
    setTextPrimary(preset.textPrimary);
    setTextMuted(preset.textMuted);
    setFontHeading(preset.fontHeading);
    setFontBody(preset.fontBody);
    setBorderRadiusScale(preset.borderRadiusScale);
    setSurfaceStyle(preset.surfaceStyle);
    setButtonVariant(preset.buttonVariant);
    setThemeMode('global');
    setIsDirty(true);
    showToast.success(`Preset "${preset.name}" aplicado en vista previa.`);
  };

  const updateSectionProp = (sectionKey: string, field: keyof SectionThemeSpec, val: any) => {
    setThemeMode('section');
    setIsDirty(true);
    setSectionThemes(prev => ({
      ...prev,
      [sectionKey]: { ...(prev[sectionKey] || {}), [field]: val },
    }));
  };

  const handleSaveAndPublish = async () => {
    // Client-side pre-validation matching backend AppSec rules
    const hexFields: [string, string][] = [
      ['Fondo Principal', bgPrimary],
      ['Superficie', bgSurface],
      ['Texto Principal', textPrimary],
      ['Texto Secundario', textMuted],
      ['Acento Primario', accentPrimary],
      ['Acento Secundario', accentSecondary],
    ];
    for (const [label, val] of hexFields) {
      if (!isValidHexColor(val)) {
        showToast.error(`Color inválido en ${label}. Usa formato HEX #RRGGBB.`);
        return;
      }
    }
    if (logoUrl && !isSafeAssetUrl(logoUrl)) {
      showToast.error('URL de Logo inválida. Usa ruta relativa (/...) o https://');
      return;
    }
    if (faviconUrl && !isSafeAssetUrl(faviconUrl)) {
      showToast.error('URL de Favicon inválida. Usa ruta relativa (/...) o https://');
      return;
    }

    setSaving(true);
    const token = localStorage.getItem('token');
    const headers = token ? { Authorization: `Bearer ${token}` } : {};
    const apiUrl = getApiUrl();

    const payload = {
      preset_name: presetName,
      bg_primary: bgPrimary,
      bg_surface: bgSurface,
      text_primary: textPrimary,
      text_muted: textMuted,
      accent_primary: accentPrimary,
      accent_secondary: accentSecondary,
      font_heading: fontHeading,
      font_body: fontBody,
      border_radius_scale: borderRadiusScale,
      surface_style: surfaceStyle,
      button_variant: buttonVariant,
      button_bg: buttonBg,
      button_bg_end: buttonBgEnd,
      button_text: buttonText,
      button_shape: buttonShape,
      button_style: buttonStyle,
      button_animation: buttonAnimation,
      logo_url: logoUrl,
      favicon_url: faviconUrl,
      theme_mode: themeMode,
      background_end: bgPrimary,
      particle_shape: particleShape,
      particle_density: particleDensity,
      particle_speed: particleSpeed,
      particle_color: particleColor,
      particle_shadow: particleShadow,
      section_themes: sectionThemes,
    };

    try {
      const res = await axios.patch(`${apiUrl}/theme/current/`, payload, { headers });
      commitPublishedTheme(res.data);
      setIsDirty(false);
      showToast.success('¡Tema guardado y publicado en todo el sitio!');
    } catch (e: any) {
      console.error('Error saving theme:', e);
      showToast.error(
        e.response?.data?.detail ||
          (typeof e.response?.data === 'object' ? Object.values(e.response.data).flat().join(' ') : '') ||
          'Error al guardar el tema en el servidor.'
      );
    } finally {
      setSaving(false);
    }
  };

  const handleDiscard = () => {
    discardDraftChanges();
    hydrateFromConfig(serverTheme);
    setIsDirty(false);
    showToast.success('Cambios descartados. Se restauró la versión publicada.');
  };

  const handleResetToDefault = async () => {
    const token = localStorage.getItem('token');
    const headers = token ? { Authorization: `Bearer ${token}` } : {};
    const apiUrl = getApiUrl();
    setSaving(true);
    try {
      const res = await axios.post(`${apiUrl}/theme/reset/`, {}, { headers });
      commitPublishedTheme(res.data);
      hydrateFromConfig(res.data);
      setIsDirty(false);
      showToast.success('Tema restaurado a Ámbar Imperial por defecto.');
    } catch {
      resetThemeToDefaults();
      applyExecutivePreset(EXECUTIVE_PRESETS[0]);
      setIsDirty(false);
    } finally {
      setSaving(false);
    }
  };

  const handleVisualInspectorSelect = (e: React.MouseEvent, sectionId: string) => {
    e.stopPropagation();
    setSelectedSectionKey(sectionId);
    setThemeMode('section');
    setIsDirty(true);
    showToast.success(`Sección "${sectionId}" seleccionada para edición.`);
  };

  const previewRadiusPx =
    RADIUS_SCALE_OPTIONS.find(r => r.id === borderRadiusScale)?.previewPx || '20px';
  const previewCardRadiusPx = borderRadiusScale === 'pill' ? '28px' : previewRadiusPx;
  const previewBlur =
    surfaceStyle === 'solid' ? '0px' : surfaceStyle === 'glass_deep' ? '24px' : '12px';

  const handleOpenLiveOverlay = () => {
    if (typeof window !== 'undefined') {
      sessionStorage.setItem('ms_ambar_live_editor', '1');
      sessionStorage.setItem('ms_ambar_theme_draft_v1', JSON.stringify(theme));
    }
    router.push(`${selectedRoutePath}?theme_editor=1`);
  };

  return (
    <div data-studio-ui="true" className="space-y-6 max-w-[1600px] mx-auto text-nature-white selection:bg-amber-honey/30">
      {/* Studio Top Bar */}
      <div className="amber-glass p-6 md:p-8 border border-white/10 relative overflow-hidden shadow-glow">
        <div className="flex flex-col xl:flex-row justify-between items-start xl:items-center gap-5">
          <div>
            <span className="text-[10px] text-amber-honey uppercase tracking-widest font-black flex items-center gap-2 mb-1.5">
              <Paintbrush size={14} className="text-amber-honey" />
              Estudio Visual de Marca y Apariencia (PaaS Design Tokens)
            </span>
            <h2 className="text-2xl md:text-3xl font-black text-white uppercase italic tracking-tight">
              Tema & Apariencia <span className="text-amber-honey">Global</span>
            </h2>
            <p className="text-white/60 text-xs max-w-2xl mt-1">
              Configura la identidad visual de Ms Ambar en tiempo real. Al publicar, los tokens CSS se propagan a la Landing, Contacto, Galería, Música, Blog y Dashboard sin parpadeos.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2.5 w-full xl:w-auto">
            {/* Dirty / Published Status Badge */}
            <div
              className={`px-3.5 py-2.5 rounded-xl border text-xs font-semibold flex items-center gap-2 ${
                isDirty
                  ? 'bg-amber-500/15 border-amber-500/40 text-amber-200'
                  : 'bg-emerald-500/10 border-emerald-500/30 text-emerald-300'
              }`}
            >
              <span
                className={`w-2 h-2 rounded-full ${
                  isDirty ? 'bg-amber-400 animate-pulse' : 'bg-emerald-400'
                }`}
              />
              {isDirty ? 'Cambios sin guardar' : 'Publicado en todo el sitio'}
            </div>

            {isDirty && (
              <button
                type="button"
                onClick={handleDiscard}
                className="min-h-[44px] px-4 py-2.5 rounded-xl bg-white/5 hover:bg-white/10 border border-white/15 text-xs font-bold text-white/80 flex items-center gap-1.5 transition-all"
              >
                <Undo2 size={14} />
                Descartar Cambios
              </button>
            )}

            <button
              type="button"
              onClick={handleResetToDefault}
              disabled={saving}
              className="min-h-[44px] px-4 py-2.5 rounded-xl bg-red-500/10 hover:bg-red-500/20 border border-red-500/25 text-xs font-bold text-red-200 flex items-center gap-1.5 transition-all disabled:opacity-50"
            >
              <RotateCcw size={14} />
              Restaurar Tema por Defecto
            </button>

            <button
              type="button"
              onClick={handleOpenLiveOverlay}
              className="min-h-[44px] px-4 py-2.5 rounded-xl bg-white/10 hover:bg-white/15 border border-amber-honey/40 text-xs font-black text-amber-honey flex items-center gap-2 transition-all"
            >
              <ExternalLink size={14} />
              Abrir Editor Visual en Vivo
            </button>

            <button
              type="button"
              onClick={handleSaveAndPublish}
              disabled={saving}
              className="min-h-[44px] px-5 py-2.5 rounded-xl bg-amber-honey hover:bg-amber-honey/90 text-nature-night font-black uppercase tracking-wider text-xs flex items-center gap-2 shadow-glow transition-all disabled:opacity-50"
            >
              {saving ? <RefreshCw className="animate-spin" size={15} /> : <Check size={15} />}
              Guardar y Publicar en Todo el Sitio
            </button>
          </div>
        </div>
      </div>

      {/* Main Split View */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        {/* Left Column: Categorized PaaS Studio Controls */}
        <div className="lg:col-span-5 space-y-5">
          {/* 1. Presets Ejecutivos (1-Click) */}
          <div className="amber-glass p-5 border border-white/10 space-y-4">
            <h3 className="text-xs font-black uppercase tracking-widest text-amber-honey flex items-center gap-2">
              <Sparkles size={15} /> Presets Ejecutivos (1-Click)
            </h3>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
              {EXECUTIVE_PRESETS.map(preset => {
                const active = presetName === preset.id;
                return (
                  <button
                    key={preset.id}
                    type="button"
                    onClick={() => applyExecutivePreset(preset)}
                    className={`min-h-[44px] p-3 rounded-xl border text-left transition-all flex items-center gap-3 ${
                      active
                        ? 'border-amber-honey bg-amber-honey/15 shadow-glow'
                        : 'border-white/10 bg-[#0d110e] hover:border-white/30'
                    }`}
                  >
                    <div className="flex -space-x-1.5 shrink-0">
                      <span
                        className="w-5 h-5 rounded-full border border-white/20"
                        style={{ backgroundColor: preset.bgPrimary }}
                      />
                      <span
                        className="w-5 h-5 rounded-full border border-white/20"
                        style={{ backgroundColor: preset.accentPrimary }}
                      />
                    </div>
                    <div className="min-w-0">
                      <div className="text-xs font-bold text-white truncate">{preset.name}</div>
                      <div className="text-[10px] text-white/55 truncate">{preset.tagline}</div>
                    </div>
                  </button>
                );
              })}
            </div>
          </div>

          {/* 2. Paleta de Colores & WCAG Contrast Guard */}
          <div className="amber-glass p-5 border border-white/10 space-y-4">
            <h3 className="text-xs font-black uppercase tracking-widest text-amber-honey flex items-center gap-2">
              <Sliders size={15} /> Paleta de Colores & Contraste WCAG
            </h3>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              {[
                { label: 'Fondo Principal', val: bgPrimary, set: setBgPrimary },
                { label: 'Superficie Tarjetas', val: bgSurface, set: setBgSurface },
                { label: 'Color de Títulos', val: headingColor, set: setHeadingColor },
                { label: 'Acento Primario', val: accentPrimary, set: setAccentPrimary },
                { label: 'Acento Secundario', val: accentSecondary, set: setAccentSecondary },
                { label: 'Texto Principal', val: textPrimary, set: setTextPrimary },
                { label: 'Texto Secundario', val: textMuted, set: setTextMuted },
              ].map(item => (
                <div key={item.label} className="space-y-1">
                  <label className="block text-[10px] font-bold uppercase tracking-wider text-white/70">
                    {item.label}
                  </label>
                  <div className="flex items-center gap-2">
                    <input
                      type="color"
                      value={isValidHexColor(item.val) ? item.val : '#000000'}
                      onChange={e => {
                        item.set(e.target.value.toUpperCase());
                        setPresetName('custom');
                        markDirty();
                      }}
                      className="w-10 h-10 rounded-lg bg-transparent border-0 cursor-pointer shrink-0"
                    />
                    <input
                      type="text"
                      value={item.val}
                      onChange={e => {
                        item.set(e.target.value);
                        setPresetName('custom');
                        markDirty();
                      }}
                      className="min-h-[44px] bg-[#0d110e] border border-white/20 rounded-xl px-3 text-xs font-mono text-white w-full focus:border-amber-honey focus:outline-none"
                    />
                  </div>
                </div>
              ))}
            </div>

            <div className="space-y-2 pt-2 border-t border-white/10">
              <span className="block text-[10px] font-black uppercase tracking-wider text-white/60">
                Auditoría Automática WCAG AA/AAA
              </span>
              <ContrastBadge label="Texto Principal vs Fondo" fg={textPrimary} bg={bgPrimary} />
              <ContrastBadge label="Texto Principal vs Tarjetas" fg={textPrimary} bg={bgSurface} />
              <ContrastBadge label="Acento vs Fondo Principal" fg={accentPrimary} bg={bgPrimary} />
            </div>
          </div>

          {/* 3. Tipografía, Geometría y Superficies */}
          <div className="amber-glass p-5 border border-white/10 space-y-4">
            <h3 className="text-xs font-black uppercase tracking-widest text-amber-honey flex items-center gap-2">
              <Type size={15} /> Tipografía, Geometría y Superficies
            </h3>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="block text-[10px] font-bold uppercase tracking-wider text-white/70 mb-1.5">
                  Tipografía Títulos
                </label>
                <select
                  value={fontHeading}
                  onChange={e => {
                    setFontHeading(e.target.value);
                    markDirty();
                  }}
                  className="min-h-[44px] w-full bg-[#0d110e] border border-white/20 rounded-xl px-3 text-xs font-bold text-white focus:border-amber-honey focus:outline-none"
                >
                  {FONT_HEADING_OPTIONS.map(f => (
                    <option key={f.id} value={f.id}>
                      {f.label}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-[10px] font-bold uppercase tracking-wider text-white/70 mb-1.5">
                  Tipografía Cuerpo
                </label>
                <select
                  value={fontBody}
                  onChange={e => {
                    setFontBody(e.target.value);
                    markDirty();
                  }}
                  className="min-h-[44px] w-full bg-[#0d110e] border border-white/20 rounded-xl px-3 text-xs font-bold text-white focus:border-amber-honey focus:outline-none"
                >
                  {FONT_BODY_OPTIONS.map(f => (
                    <option key={f.id} value={f.id}>
                      {f.label}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div>
              <label className="block text-[10px] font-bold uppercase tracking-wider text-white/70 mb-1.5">
                Radio de Bordes
              </label>
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
                {RADIUS_SCALE_OPTIONS.map(opt => (
                  <button
                    key={opt.id}
                    type="button"
                    onClick={() => {
                      setBorderRadiusScale(opt.id);
                      markDirty();
                    }}
                    className={`min-h-[44px] px-2.5 py-2 rounded-xl border text-[11px] font-bold transition-all ${
                      borderRadiusScale === opt.id
                        ? 'bg-amber-honey text-black border-amber-honey'
                        : 'bg-[#0d110e] text-white/80 border-white/15 hover:border-white/35'
                    }`}
                  >
                    {opt.label}
                  </button>
                ))}
              </div>
            </div>

            <div className="space-y-3 pt-3 border-t border-white/10">
              <label className="block text-[10px] font-black uppercase tracking-wider text-amber-honey">
                Personalización de Botones (Color, Forma, Estilo y Animación)
              </label>

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
                <div>
                  <span className="block text-[10px] font-bold text-white/65 mb-1">Fondo Botón</span>
                  <div className="flex items-center gap-1.5">
                    <input
                      type="color"
                      value={isValidHexColor(buttonBg) ? buttonBg : '#E5A93B'}
                      onChange={e => {
                        const val = e.target.value.toUpperCase();
                        setButtonBg(val);
                        setButtonText(getAccessibleTextColor(val, bgPrimary));
                        markDirty();
                      }}
                      className="w-9 h-9 rounded-lg bg-transparent border-0 cursor-pointer"
                    />
                    <input
                      type="text"
                      value={buttonBg}
                      onChange={e => { setButtonBg(e.target.value); markDirty(); }}
                      className="min-h-[38px] bg-[#0d110e] border border-white/20 rounded-xl px-2 text-xs font-mono text-white w-full"
                    />
                  </div>
                </div>
                <div>
                  <span className="block text-[10px] font-bold text-white/65 mb-1">Degradado Fin</span>
                  <div className="flex items-center gap-1.5">
                    <input
                      type="color"
                      value={isValidHexColor(buttonBgEnd) ? buttonBgEnd : '#22A6B7'}
                      onChange={e => { setButtonBgEnd(e.target.value.toUpperCase()); markDirty(); }}
                      className="w-9 h-9 rounded-lg bg-transparent border-0 cursor-pointer"
                    />
                    <input
                      type="text"
                      value={buttonBgEnd}
                      onChange={e => { setButtonBgEnd(e.target.value); markDirty(); }}
                      className="min-h-[38px] bg-[#0d110e] border border-white/20 rounded-xl px-2 text-xs font-mono text-white w-full"
                    />
                  </div>
                </div>
                <div>
                  <span className="block text-[10px] font-bold text-white/65 mb-1">Texto Botón</span>
                  <div className="flex items-center gap-1.5">
                    <input
                      type="color"
                      value={isValidHexColor(buttonText) ? buttonText : '#080C0A'}
                      onChange={e => { setButtonText(e.target.value.toUpperCase()); markDirty(); }}
                      className="w-9 h-9 rounded-lg bg-transparent border-0 cursor-pointer"
                    />
                    <input
                      type="text"
                      value={buttonText}
                      onChange={e => { setButtonText(e.target.value); markDirty(); }}
                      className="min-h-[38px] bg-[#0d110e] border border-white/20 rounded-xl px-2 text-xs font-mono text-white w-full"
                    />
                  </div>
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
                <div>
                  <span className="block text-[10px] font-bold text-white/65 mb-1">Forma</span>
                  <select
                    value={buttonShape}
                    onChange={e => { setButtonShape(e.target.value as ButtonShape); markDirty(); }}
                    className="min-h-[44px] w-full bg-[#0d110e] border border-white/20 rounded-xl px-3 text-xs font-bold text-white"
                  >
                    <option value="PILL">Cápsula (9999px)</option>
                    <option value="ROUNDED">Moderno (12px)</option>
                    <option value="SOFT">Suave (6px)</option>
                    <option value="SHARP">Ejecutivo Recto (2px)</option>
                    <option value="CHAMFERED">Biselado Geométrico</option>
                  </select>
                </div>
                <div>
                  <span className="block text-[10px] font-bold text-white/65 mb-1">Estilo Visual</span>
                  <select
                    value={buttonStyle}
                    onChange={e => { setButtonStyle(e.target.value as ButtonStyle); markDirty(); }}
                    className="min-h-[44px] w-full bg-[#0d110e] border border-white/20 rounded-xl px-3 text-xs font-bold text-white"
                  >
                    <option value="SOLID">Sólido Ejecutivo</option>
                    <option value="GRADIENT">Degradado Dinámico</option>
                    <option value="OUTLINE">Contorno Minimalista</option>
                    <option value="GLASS">Cristal Translúcido</option>
                    <option value="NEON_GLOW">Aura Luminosa</option>
                  </select>
                </div>
                <div>
                  <span className="block text-[10px] font-bold text-white/65 mb-1">Animación</span>
                  <select
                    value={buttonAnimation}
                    onChange={e => { setButtonAnimation(e.target.value as ButtonAnimation); markDirty(); }}
                    className="min-h-[44px] w-full bg-[#0d110e] border border-white/20 rounded-xl px-3 text-xs font-bold text-white"
                  >
                    <option value="NONE">Estático / Suave</option>
                    <option value="MAGNETIC_LIFT">Elevación 1.03x</option>
                    <option value="SHIMMER">Destello Diagonal</option>
                    <option value="PULSE_GLOW">Pulso Luminoso</option>
                    <option value="BORDER_BEAM">Haz en Contorno</option>
                  </select>
                </div>
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="block text-[10px] font-bold uppercase tracking-wider text-white/70 mb-1.5">
                  Estilo de Superficie
                </label>
                <select
                  value={surfaceStyle}
                  onChange={e => {
                    setSurfaceStyle(e.target.value as SurfaceStyle);
                    markDirty();
                  }}
                  className="min-h-[44px] w-full bg-[#0d110e] border border-white/20 rounded-xl px-3 text-xs font-bold text-white focus:border-amber-honey focus:outline-none"
                >
                  {SURFACE_STYLE_OPTIONS.map(s => (
                    <option key={s.id} value={s.id}>
                      {s.label} — {s.desc}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-[10px] font-bold uppercase tracking-wider text-white/70 mb-1.5">
                  Estilo de Botones
                </label>
                <div className="grid grid-cols-3 gap-1.5">
                  {BUTTON_VARIANT_OPTIONS.map(b => (
                    <button
                      key={b.id}
                      type="button"
                      onClick={() => {
                        setButtonVariant(b.id);
                        markDirty();
                      }}
                      className={`min-h-[44px] px-2 rounded-xl border text-[11px] font-bold transition-all ${
                        buttonVariant === b.id
                          ? 'bg-amber-honey text-black border-amber-honey'
                          : 'bg-[#0d110e] text-white/80 border-white/15'
                      }`}
                    >
                      {b.label}
                    </button>
                  ))}
                </div>
              </div>
            </div>
          </div>

          {/* 4. Identidad Visual */}
          <div className="amber-glass p-5 border border-white/10 space-y-3">
            <h3 className="text-xs font-black uppercase tracking-widest text-amber-honey flex items-center gap-2">
              <ImageIcon size={15} /> Identidad Visual (Logo & Favicon)
            </h3>
            <div className="space-y-3">
              <div>
                <label className="block text-[10px] font-bold uppercase tracking-wider text-white/70 mb-1">
                  URL del Logo (HTTPS o ruta /...)
                </label>
                <input
                  type="text"
                  value={logoUrl}
                  onChange={e => {
                    setLogoUrl(e.target.value);
                    markDirty();
                  }}
                  placeholder="/logos/ms_ambar_logo_b.png"
                  className="min-h-[44px] w-full bg-[#0d110e] border border-white/20 rounded-xl px-3 text-xs font-mono text-white focus:border-amber-honey focus:outline-none"
                />
              </div>
              <div>
                <label className="block text-[10px] font-bold uppercase tracking-wider text-white/70 mb-1">
                  URL del Favicon (HTTPS o ruta /...)
                </label>
                <input
                  type="text"
                  value={faviconUrl}
                  onChange={e => {
                    setFaviconUrl(e.target.value);
                    markDirty();
                  }}
                  placeholder="/favicon.ico"
                  className="min-h-[44px] w-full bg-[#0d110e] border border-white/20 rounded-xl px-3 text-xs font-mono text-white focus:border-amber-honey focus:outline-none"
                />
              </div>
            </div>
          </div>

          {/* 5. Selector Contextual de Página & Sección */}
          <div className="amber-glass p-5 border border-white/10 space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-xs font-black uppercase tracking-widest text-amber-honey flex items-center gap-2">
                <Compass size={15} /> Selector Contextual de Página
              </h3>
              <button
                type="button"
                onClick={() => {
                  clearSectionOverrides();
                  setSectionThemes({});
                  setThemeMode('global');
                  markDirty();
                  showToast.success('Secciones reajustadas a la paleta global.');
                }}
                className="text-[10px] text-white/60 hover:text-amber-honey font-bold"
              >
                Limpiar Secciones
              </button>
            </div>

            <div>
              <label htmlFor="page-active-select" className="block text-[10px] font-black uppercase tracking-wider text-white/70 mb-1.5">
                Página Activa a Editar:
              </label>
              <select
                id="page-active-select"
                value={selectedRoutePath}
                onChange={e => {
                  const newPath = e.target.value;
                  setSelectedRoutePath(newPath);
                  const r = PAGE_ROUTES.find(p => p.path === newPath);
                  if (r && r.sections.length > 0) setSelectedSectionKey(r.sections[0].id);
                }}
                className="min-h-[44px] w-full bg-[#0d110e] border border-white/20 rounded-xl px-3 text-xs font-bold text-white focus:border-amber-honey focus:outline-none"
              >
                {PAGE_ROUTES.map(route => (
                  <option key={route.path} value={route.path}>
                    {route.name} ({route.path})
                  </option>
                ))}
              </select>
            </div>

            <div className="grid grid-cols-2 gap-2">
              <button
                type="button"
                onClick={() => {
                  setThemeMode('global');
                  markDirty();
                }}
                className={`min-h-[44px] rounded-xl text-[10px] font-black uppercase tracking-wider border ${
                  themeMode === 'global'
                    ? 'bg-amber-honey text-black border-amber-honey'
                    : 'bg-[#0d110e] text-white/70 border-white/15'
                }`}
              >
                Paleta Global
              </button>
              <button
                type="button"
                onClick={() => {
                  setThemeMode('section');
                  markDirty();
                }}
                className={`min-h-[44px] rounded-xl text-[10px] font-black uppercase tracking-wider border ${
                  themeMode === 'section'
                    ? 'bg-amber-honey text-black border-amber-honey'
                    : 'bg-[#0d110e] text-white/70 border-white/15'
                }`}
              >
                Por Sección ({selectedSectionKey})
              </button>
            </div>

            {themeMode === 'section' && (
              <div className="p-3 rounded-xl bg-white/5 border border-white/10 space-y-2">
                <div className="text-[10px] font-bold uppercase text-amber-honey">
                  Override de sección: {selectedSectionKey}
                </div>
                <div className="flex items-center gap-2">
                  <input
                    type="color"
                    value={sectionThemes[selectedSectionKey]?.bg_color || bgSurface}
                    onChange={e => updateSectionProp(selectedSectionKey, 'bg_color', e.target.value)}
                    className="w-8 h-8 rounded bg-transparent border-0 cursor-pointer"
                  />
                  <span className="text-xs text-white/70">Fondo de sección</span>
                </div>
              </div>
            )}
          </div>

          {/* 6. Fondo de Partículas & Efectos */}
          <div className="amber-glass p-5 border border-white/10 space-y-4">
            <h3 className="text-xs font-black uppercase tracking-widest text-amber-honey flex items-center gap-2">
              <Shapes size={15} /> Fondo de Partículas & Efectos
            </h3>

            <div>
              <label className="block text-[10px] font-black uppercase tracking-wider text-white/70 mb-1.5">
                Forma / Geometría de Partículas:
              </label>
              <select
                value={particleShape}
                onChange={e => {
                  setParticleShape(e.target.value);
                  markDirty();
                }}
                className="min-h-[44px] w-full bg-[#0d110e] border border-white/20 rounded-xl px-3 text-xs font-bold text-white focus:border-amber-honey focus:outline-none"
              >
                {SHAPE_OPTIONS.map(shape => (
                  <option key={shape.id} value={shape.id}>
                    {shape.icon} {shape.label}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <div className="flex items-center justify-between mb-1">
                <label className="text-[10px] font-black uppercase tracking-wider text-white/70">
                  Densidad (Cantidad de Partículas):
                </label>
                <span className="text-xs font-mono font-bold text-amber-honey">{particleDensity} pts</span>
              </div>
              <input
                type="range"
                min="10"
                max="200"
                step="5"
                value={particleDensity}
                onChange={e => {
                  setParticleDensity(parseInt(e.target.value, 10));
                  markDirty();
                }}
                className="w-full accent-amber-honey cursor-pointer h-2 bg-white/10 rounded-lg"
              />
            </div>

            <div>
              <div className="flex items-center justify-between mb-1">
                <label className="text-[10px] font-black uppercase tracking-wider text-white/70">
                  Velocidad de Movimiento:
                </label>
                <span className="text-xs font-mono font-bold text-amber-honey">{particleSpeed.toFixed(1)}x</span>
              </div>
              <input
                type="range"
                min="0.1"
                max="3.0"
                step="0.1"
                value={particleSpeed}
                onChange={e => {
                  setParticleSpeed(parseFloat(e.target.value));
                  markDirty();
                }}
                className="w-full accent-amber-honey cursor-pointer h-2 bg-white/10 rounded-lg"
              />
            </div>
          </div>
        </div>

        {/* Right Column: Interactive Live Split Preview */}
        <div className="lg:col-span-7 space-y-4 lg:sticky lg:top-24">
          <div className="flex flex-wrap items-center justify-between gap-3 px-1">
            <div className="flex items-center gap-2">
              <Eye className="text-amber-honey" size={18} />
              <h3 className="text-xs font-black uppercase tracking-widest text-white">
                Vista Previa en Vivo (&lt;16ms)
              </h3>
            </div>

            <div className="flex items-center gap-1.5 bg-[#0d110e] p-1 rounded-xl border border-white/15">
              <button
                type="button"
                onClick={() => setPreviewMode('landing')}
                className={`min-h-[38px] px-3 rounded-lg text-[11px] font-bold flex items-center gap-1.5 transition-all ${
                  previewMode === 'landing' ? 'bg-amber-honey text-black' : 'text-white/70 hover:text-white'
                }`}
              >
                <Monitor size={13} /> Landing
              </button>
              <button
                type="button"
                onClick={() => setPreviewMode('inner')}
                className={`min-h-[38px] px-3 rounded-lg text-[11px] font-bold flex items-center gap-1.5 transition-all ${
                  previewMode === 'inner' ? 'bg-amber-honey text-black' : 'text-white/70 hover:text-white'
                }`}
              >
                <FileText size={13} /> Páginas Internas
              </button>
              <button
                type="button"
                onClick={() => setPreviewMode('mobile')}
                className={`min-h-[38px] px-3 rounded-lg text-[11px] font-bold flex items-center gap-1.5 transition-all ${
                  previewMode === 'mobile' ? 'bg-amber-honey text-black' : 'text-white/70 hover:text-white'
                }`}
              >
                <Smartphone size={13} /> Móvil 390px
              </button>
            </div>
          </div>

          {/* Real-Page Live Iframe Preview */}
          <div
            className={`mx-auto transition-all duration-300 border border-white/15 overflow-hidden shadow-2xl bg-black ${
              previewMode === 'mobile' ? 'max-w-[390px] rounded-[2.5rem]' : 'w-full rounded-3xl'
            }`}
          >
            <div className="px-4 py-2.5 bg-[#0d110e] border-b border-white/10 flex items-center justify-between text-[11px] text-white/60">
              <span className="font-mono truncate">
                Vista real: {previewMode === 'inner' && selectedRoutePath === '/' ? '/contacto' : selectedRoutePath}
              </span>
              <button
                type="button"
                onClick={handleOpenLiveOverlay}
                className="text-amber-honey hover:underline font-bold flex items-center gap-1 shrink-0 ml-2"
              >
                <ExternalLink size={12} /> Editar sobre esta página
              </button>
            </div>
            <iframe
              ref={iframeRef}
              title="Vista Previa Real Ms Ambar"
              src={`${previewMode === 'inner' && selectedRoutePath === '/' ? '/contacto' : selectedRoutePath}?theme_preview=1`}
              onLoad={syncIframeTheme}
              className="w-full h-[640px] border-0 bg-transparent"
            />
          </div>

          {/* Interactive Section Quick-Select Chips (maintains section inspector access) */}
          <div className="amber-glass p-4 border border-white/10">
            <div className="text-[10px] font-black uppercase tracking-widest text-white/60 mb-2">
              Secciones rápidas de {currentRouteSpec.name} (clic para inspeccionar):
            </div>
            <div className="flex flex-wrap gap-2">
              {currentRouteSpec.sections.map(sec => (
                <button
                  key={sec.id}
                  type="button"
                  onClick={e => handleVisualInspectorSelect(e, sec.id)}
                  onMouseEnter={() => setHoveredSectionKey(sec.id)}
                  onMouseLeave={() => setHoveredSectionKey(null)}
                  className={`px-3 py-1.5 rounded-xl border text-[11px] font-bold transition-all ${
                    selectedSectionKey === sec.id || hoveredSectionKey === sec.id
                      ? 'bg-amber-honey text-black border-amber-honey'
                      : 'bg-white/5 text-white/80 border-white/10 hover:border-white/30'
                  }`}
                >
                  {sec.icon} {sec.label}
                </button>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};

export default ThemeManager;
