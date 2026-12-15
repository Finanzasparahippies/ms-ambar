/**
 * @file LiveThemeOverlay.tsx
 * @description Estudio Visual en Vivo (Two-Part Studio Shell: Top Command Bar 48px + Docked Inspector Sidebar).
 * Superpone controles de edición sobre las páginas reales de Ms Ambar sin obstruir el contenido,
 * con historial Undo/Redo (Ctrl+Z / Ctrl+Shift+Z), selector de viewport (Escritorio/Tablet/Móvil),
 * inspector de secciones [data-section-key], aislamiento visual [data-studio-ui] y Zero-Push hasta publicar.
 */

import React, { useEffect, useState, useMemo, useCallback, useRef } from 'react';
import { useRouter } from 'next/router';
import axios from 'axios';
import {
  useEventTheme,
  ThemeConfig,
  EXECUTIVE_PRESETS,
  BorderRadiusScale,
  SurfaceStyle,
  ButtonVariant,
  ButtonShape,
  ButtonStyle,
  ButtonAnimation,
  isValidHexColor,
} from '../context/EventThemeContext';
import {
  Paintbrush,
  Check,
  Undo2,
  Redo2,
  X,
  Crosshair,
  Sparkles,
  ShieldCheck,
  AlertTriangle,
  RefreshCw,
  Monitor,
  Tablet,
  Smartphone,
  PanelRightClose,
  PanelRightOpen,
  RotateCcw,
} from 'lucide-react';
import { showToast } from '../lib/notifications';
import { getApiUrl, getAccessibleTextColor, getContrastRatio, getWcagLevel } from '../lib/utils';

const LIVE_ROUTES = [
  { path: '/', label: 'Landing Page (Inicio)' },
  { path: '/comprar-boletos', label: 'Comprar Boletos' },
  { path: '/galeria', label: 'Galería' },
  { path: '/musica', label: 'Música' },
  { path: '/ambar-te-escribe', label: 'Ambar te Escribe' },
  { path: '/blog', label: 'Blog' },
  { path: '/contacto', label: 'Contacto & Prensa' },
  { path: '/tour', label: 'Gira / Tour' },
];

const SECTION_LABELS: Record<string, string> = {
  hero: 'Hero Banner',
  biography: 'Biografía & Cantautora',
  events_grid: 'Próximos Conciertos',
  contact_section: 'Contacto & Press Kit',
  tarot_experience: 'Experiencia Tarot',
  tour_timeline: 'Línea de Tiempo Gira',
  vip_experience: 'Experiencia VIP',
  gallery_header: 'Encabezado Galería',
  gallery_grid: 'Grilla Galería',
  tickets_page: 'Taquilla & Eventos',
  seating_map: 'Mapa de Asientos',
  musica: 'Música & Discografía',
  blog_section: 'Blog & Artículos',
  ambar_te_escribe: 'Ambar te Escribe',
  navbar: 'Navegación (Navbar)',
  footer: 'Pie de Página (Footer)',
};

const BUTTON_SHAPE_ITEMS: { id: ButtonShape; label: string; radius: string }[] = [
  { id: 'PILL', label: 'Cápsula', radius: '9999px' },
  { id: 'ROUNDED', label: 'Moderno', radius: '12px' },
  { id: 'SOFT', label: 'Suave', radius: '6px' },
  { id: 'SHARP', label: 'Recto', radius: '2px' },
  { id: 'CHAMFERED', label: 'Biselado', radius: '0px' },
];

const BUTTON_STYLE_ITEMS: { id: ButtonStyle; label: string }[] = [
  { id: 'SOLID', label: 'Sólido' },
  { id: 'GRADIENT', label: 'Degradado' },
  { id: 'OUTLINE', label: 'Contorno' },
  { id: 'GLASS', label: 'Cristal' },
  { id: 'NEON_GLOW', label: 'Neón' },
];

const BUTTON_ANIM_ITEMS: { id: ButtonAnimation; label: string }[] = [
  { id: 'NONE', label: 'Ninguna' },
  { id: 'MAGNETIC_LIFT', label: 'Elevación' },
  { id: 'SHIMMER', label: 'Destello' },
  { id: 'PULSE_GLOW', label: 'Pulso' },
  { id: 'BORDER_BEAM', label: 'Borde' },
];

const MAX_HISTORY = 30;

function decodeJwtPayload(token: string): Record<string, any> | null {
  try {
    const base64 = token.split('.')[1].replace(/-/g, '+').replace(/_/g, '/');
    return JSON.parse(atob(base64));
  } catch {
    return null;
  }
}

export const LiveThemeOverlay: React.FC = () => {
  const router = useRouter();
  const { theme, serverTheme, setThemeOverride, commitPublishedTheme, discardDraftChanges } =
    useEventTheme();

  const [isVisible, setIsVisible] = useState(false);
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [viewport, setViewport] = useState<'desktop' | 'tablet' | 'mobile'>('desktop');
  const [inspectMode, setInspectMode] = useState(false);
  const [hoveredBox, setHoveredBox] = useState<{ rect: DOMRect; key: string; label: string } | null>(null);
  const [selectedSectionKey, setSelectedSectionKey] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState<'global' | 'section' | 'style'>('global');
  const [publishing, setPublishing] = useState(false);

  // In-memory Undo/Redo History Stack (max 30 snapshots)
  const [history, setHistory] = useState<ThemeConfig[]>([]);
  const [historyIndex, setHistoryIndex] = useState<number>(-1);
  const isApplyingHistoryRef = useRef(false);

  // Verify admin JWT & studio activation flag
  useEffect(() => {
    if (typeof window === 'undefined') return;
    if (window.location.search.includes('theme_preview=1')) {
      setIsVisible(false);
      return;
    }

    const token = localStorage.getItem('token');
    const payload = token ? decodeJwtPayload(token) : null;
    const isAdmin =
      !!payload &&
      !!payload.is_staff &&
      !(payload.exp && Date.now() / 1000 > payload.exp);

    if (!isAdmin) {
      setIsVisible(false);
      return;
    }

    if (window.location.search.includes('theme_editor=1')) {
      sessionStorage.setItem('ms_ambar_live_editor', '1');
    }
    const flagActive = sessionStorage.getItem('ms_ambar_live_editor') === '1';
    const isDashboard = router.pathname.startsWith('/dashboard');
    setIsVisible(flagActive && !isDashboard);
  }, [router.pathname, router.asPath]);

  // Seed initial history snapshot when studio opens
  useEffect(() => {
    if (isVisible && history.length === 0) {
      setHistory([theme]);
      setHistoryIndex(0);
    }
  }, [isVisible, history.length, theme]);

  // Manage non-obstructive workspace attributes on <html>
  useEffect(() => {
    if (typeof document === 'undefined') return;
    const root = document.documentElement;
    if (isVisible) {
      root.setAttribute('data-studio-active', 'true');
      root.setAttribute('data-studio-viewport', viewport);
      root.setAttribute('data-studio-sidebar', sidebarOpen ? 'open' : 'collapsed');
    } else {
      root.removeAttribute('data-studio-active');
      root.removeAttribute('data-studio-viewport');
      root.removeAttribute('data-studio-sidebar');
    }
    return () => {
      root.removeAttribute('data-studio-active');
      root.removeAttribute('data-studio-viewport');
      root.removeAttribute('data-studio-sidebar');
    };
  }, [isVisible, viewport, sidebarOpen]);

  const applyDraftWithHistory = useCallback(
    (patch: Partial<ThemeConfig>) => {
      const nextTheme: ThemeConfig = { ...theme, ...patch };
      setThemeOverride(patch);
      if (!isApplyingHistoryRef.current) {
        setHistory(prev => {
          const sliced = prev.slice(0, historyIndex + 1);
          const appended = [...sliced, nextTheme].slice(-MAX_HISTORY);
          setHistoryIndex(appended.length - 1);
          return appended;
        });
      }
    },
    [theme, historyIndex, setThemeOverride]
  );

  const canUndo = historyIndex > 0;
  const canRedo = historyIndex >= 0 && historyIndex < history.length - 1;

  const handleUndo = useCallback(() => {
    if (!canUndo) return;
    const prevSnapshot = history[historyIndex - 1];
    if (!prevSnapshot) return;
    isApplyingHistoryRef.current = true;
    setHistoryIndex(i => i - 1);
    setThemeOverride(prevSnapshot);
    setTimeout(() => {
      isApplyingHistoryRef.current = false;
    }, 0);
  }, [canUndo, history, historyIndex, setThemeOverride]);

  const handleRedo = useCallback(() => {
    if (!canRedo) return;
    const nextSnapshot = history[historyIndex + 1];
    if (!nextSnapshot) return;
    isApplyingHistoryRef.current = true;
    setHistoryIndex(i => i + 1);
    setThemeOverride(nextSnapshot);
    setTimeout(() => {
      isApplyingHistoryRef.current = false;
    }, 0);
  }, [canRedo, history, historyIndex, setThemeOverride]);

  // Keyboard shortcuts: Ctrl+Z / Ctrl+Shift+Z
  useEffect(() => {
    if (!isVisible) return;
    const onKeyDown = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null;
      if (target && (target.tagName === 'INPUT' || target.tagName === 'TEXTAREA')) return;
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'z') {
        e.preventDefault();
        if (e.shiftKey) handleRedo();
        else handleUndo();
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [isVisible, handleUndo, handleRedo]);

  // Interactive DOM Section Inspector ([data-section-key])
  useEffect(() => {
    if (!isVisible || !inspectMode) {
      setHoveredBox(null);
      return;
    }

    const handleMouseMove = (e: MouseEvent) => {
      const target = e.target as HTMLElement | null;
      if (!target || target.closest('[data-studio-ui="true"]')) {
        setHoveredBox(null);
        return;
      }
      const sectionEl = target.closest('[data-section-key]') as HTMLElement | null;
      if (sectionEl) {
        const key = sectionEl.getAttribute('data-section-key') || 'section';
        const label = SECTION_LABELS[key] || key;
        setHoveredBox({ rect: sectionEl.getBoundingClientRect(), key, label });
      } else {
        setHoveredBox(null);
      }
    };

    const handleClick = (e: MouseEvent) => {
      const target = e.target as HTMLElement | null;
      if (!target || target.closest('[data-studio-ui="true"]')) return;
      const sectionEl = target.closest('[data-section-key]') as HTMLElement | null;
      if (sectionEl) {
        e.preventDefault();
        e.stopPropagation();
        const key = sectionEl.getAttribute('data-section-key') || 'section';
        setSelectedSectionKey(key);
        setActiveTab('section');
        setSidebarOpen(true);
        setInspectMode(false);
        setHoveredBox(null);
        showToast.success(`Sección "${SECTION_LABELS[key] || key}" seleccionada.`);
      }
    };

    document.addEventListener('mousemove', handleMouseMove, true);
    document.addEventListener('click', handleClick, true);
    return () => {
      document.removeEventListener('mousemove', handleMouseMove, true);
      document.removeEventListener('click', handleClick, true);
    };
  }, [isVisible, inspectMode]);

  const isDirty = useMemo(() => {
    return (
      theme.bgPrimary !== serverTheme.bgPrimary ||
      theme.bgSurface !== serverTheme.bgSurface ||
      theme.textPrimary !== serverTheme.textPrimary ||
      theme.textMuted !== serverTheme.textMuted ||
      theme.accentPrimary !== serverTheme.accentPrimary ||
      theme.accentSecondary !== serverTheme.accentSecondary ||
      theme.headingColor !== serverTheme.headingColor ||
      theme.fontHeading !== serverTheme.fontHeading ||
      theme.fontBody !== serverTheme.fontBody ||
      theme.borderRadiusScale !== serverTheme.borderRadiusScale ||
      theme.surfaceStyle !== serverTheme.surfaceStyle ||
      theme.buttonVariant !== serverTheme.buttonVariant ||
      theme.buttonBg !== serverTheme.buttonBg ||
      theme.buttonBgEnd !== serverTheme.buttonBgEnd ||
      theme.buttonText !== serverTheme.buttonText ||
      theme.buttonShape !== serverTheme.buttonShape ||
      theme.buttonStyle !== serverTheme.buttonStyle ||
      theme.buttonAnimation !== serverTheme.buttonAnimation ||
      theme.themeMode !== serverTheme.themeMode ||
      JSON.stringify(theme.sectionThemes || {}) !== JSON.stringify(serverTheme.sectionThemes || {})
    );
  }, [theme, serverTheme]);

  if (!isVisible) return null;

  const bgPrimary = theme.bgPrimary || theme.backgroundStart || '#080C0A';
  const bgSurface = theme.bgSurface || theme.cardBackground || '#0C0F0D';
  const textPrimary = theme.textPrimary || theme.textColor || '#F4F6F0';
  const textMuted = theme.textMuted || '#9CA3AF';
  const accentPrimary = theme.accentPrimary || theme.primaryColor || '#E5A93B';
  const accentSecondary = theme.accentSecondary || theme.secondaryColor || '#22A6B7';
  const headingColor = theme.headingColor || accentPrimary;
  const buttonBg = theme.buttonBg || accentPrimary;
  const buttonBgEnd = theme.buttonBgEnd || accentSecondary;
  const buttonText = theme.buttonText || getAccessibleTextColor(buttonBg, bgPrimary);
  const buttonShape: ButtonShape = theme.buttonShape || 'ROUNDED';
  const buttonStyle: ButtonStyle = theme.buttonStyle || 'SOLID';
  const buttonAnimation: ButtonAnimation = theme.buttonAnimation || 'MAGNETIC_LIFT';

  const textBgRatio = getContrastRatio(textPrimary, bgPrimary);
  const textBgLevel = getWcagLevel(textBgRatio);
  const headingBgRatio = getContrastRatio(headingColor, bgPrimary);
  const headingBgLevel = getWcagLevel(headingBgRatio);

  const updateColor = (field: string, value: string) => {
    const patch: Record<string, any> = { [field]: value, presetName: 'custom' };
    if (field === 'bgPrimary') patch.backgroundStart = value;
    if (field === 'bgSurface') patch.cardBackground = value;
    if (field === 'textPrimary') patch.textColor = value;
    if (field === 'accentPrimary') {
      patch.primaryColor = value;
      patch.buttonBg = value;
      patch.buttonText = getAccessibleTextColor(value, bgPrimary);
    }
    if (field === 'accentSecondary') patch.secondaryColor = value;
    applyDraftWithHistory(patch);
  };

  const updateSectionOverride = (sectionKey: string, field: string, value: string) => {
    const current = theme.sectionThemes || {};
    applyDraftWithHistory({
      themeMode: 'section',
      sectionThemes: {
        ...current,
        [sectionKey]: { ...(current[sectionKey] || {}), [field]: value },
      },
    });
  };

  const handleRestoreSectionToGlobal = (sectionKey: string) => {
    const copy = { ...(theme.sectionThemes || {}) };
    delete copy[sectionKey];
    applyDraftWithHistory({
      sectionThemes: copy,
      themeMode: Object.keys(copy).length === 0 ? 'global' : 'section',
    });
    showToast.success(`Sección "${SECTION_LABELS[sectionKey] || sectionKey}" restaurada al tema global.`);
  };

  const handlePublish = async () => {
    if (
      !isValidHexColor(bgPrimary) ||
      !isValidHexColor(bgSurface) ||
      !isValidHexColor(textPrimary) ||
      !isValidHexColor(accentPrimary)
    ) {
      showToast.error('Verifica que todos los colores tengan formato HEX válido (#RRGGBB).');
      return;
    }

    setPublishing(true);
    const token = localStorage.getItem('token');
    const headers = token ? { Authorization: `Bearer ${token}` } : {};
    const apiUrl = getApiUrl();

    try {
      const res = await axios.patch(
        `${apiUrl}/theme/current/`,
        {
          preset_name: theme.presetName || 'custom',
          bg_primary: bgPrimary,
          bg_surface: bgSurface,
          text_primary: textPrimary,
          text_muted: textMuted,
          accent_primary: accentPrimary,
          accent_secondary: accentSecondary,
          font_heading: theme.fontHeading || theme.fontPreset || 'cormorant',
          font_body: theme.fontBody || 'outfit',
          border_radius_scale: theme.borderRadiusScale || 'soft',
          surface_style: theme.surfaceStyle || 'glass_subtle',
          button_variant: theme.buttonVariant || 'solid',
          button_bg: buttonBg,
          button_bg_end: buttonBgEnd,
          button_text: buttonText,
          button_shape: buttonShape,
          button_style: buttonStyle,
          button_animation: buttonAnimation,
          theme_mode: theme.themeMode || 'global',
          background_end: bgPrimary,
          section_themes: theme.sectionThemes || {},
        },
        { headers }
      );
      commitPublishedTheme(res.data);
      setHistory([theme]);
      setHistoryIndex(0);
      showToast.success('¡Tema publicado en todo el sitio!');
    } catch (err: any) {
      showToast.error(err.response?.data?.detail || 'Error al publicar el tema.');
    } finally {
      setPublishing(false);
    }
  };

  const handleExit = () => {
    sessionStorage.removeItem('ms_ambar_live_editor');
    setIsVisible(false);
    if (router.asPath.includes('theme_editor=1')) {
      router.replace(router.pathname, undefined, { shallow: true });
    }
  };

  const schemeLabel =
    typeof document !== 'undefined' &&
    document.documentElement.getAttribute('data-theme-scheme') === 'light'
      ? 'Claro (Light)'
      : 'Oscuro (Dark)';

  return (
    <>
      {/* Non-layout-shifting Section Inspector Outline */}
      {inspectMode && hoveredBox && (
        <div
          className="fixed pointer-events-none z-[9997] transition-all duration-75"
          style={{
            top: hoveredBox.rect.top,
            left: hoveredBox.rect.left,
            width: hoveredBox.rect.width,
            height: hoveredBox.rect.height,
            outline: '2px solid #E5A93B',
            outlineOffset: '-2px',
            backgroundColor: 'rgba(229, 169, 59, 0.08)',
          }}
        >
          <span className="inline-block bg-[#E5A93B] text-black text-[10px] font-black uppercase tracking-wider px-2.5 py-1 rounded-br-lg shadow">
            {hoveredBox.label}
          </span>
        </div>
      )}

      {/* 1. Top Studio Command Bar (48px Sticky Glassmorphic Header) */}
      <header
        data-studio-ui="true"
        className="fixed top-0 left-0 right-0 h-12 z-[9999] bg-[#0B0D10]/95 backdrop-blur-xl border-b border-white/15 px-3 flex items-center justify-between gap-2 text-[#F4F6F0] shadow-xl overflow-x-auto studio-scroll"
      >
        <div className="flex items-center gap-2 shrink-0">
          <div className="flex items-center gap-1.5 pr-2 border-r border-white/15">
            <Paintbrush size={14} className="text-[#E5A93B]" />
            <span className="text-[11px] font-black tracking-wide hidden sm:inline">
              ms-ambar · Estudio Visual
            </span>
          </div>

          <select
            aria-label="Ruta en vivo"
            value={router.pathname}
            onChange={e => router.push(e.target.value)}
            className="h-8 bg-[#12161B] border border-white/15 rounded-lg px-2 text-xs font-semibold text-white focus:border-[#E5A93B] focus:outline-none"
          >
            {LIVE_ROUTES.map(r => (
              <option key={r.path} value={r.path}>
                {r.label}
              </option>
            ))}
          </select>

          <button
            type="button"
            onClick={() => setInspectMode(v => !v)}
            className={`h-8 px-2.5 rounded-lg border text-[11px] font-bold flex items-center gap-1.5 transition-all ${
              inspectMode
                ? 'bg-[#E5A93B] text-black border-[#E5A93B]'
                : 'bg-[#12161B] text-white/85 border-white/15 hover:border-white/35'
            }`}
            title="Inspeccionar sección en página"
          >
            <Crosshair size={13} />
            <span className="hidden md:inline">{inspectMode ? 'Elige sección...' : 'Inspeccionar'}</span>
          </button>
        </div>

        {/* Center Viewport Switcher */}
        <div className="hidden lg:flex items-center gap-1 bg-[#12161B] p-0.5 rounded-lg border border-white/10 shrink-0">
          {[
            { id: 'desktop', label: 'Escritorio', icon: <Monitor size={13} /> },
            { id: 'tablet', label: '768px', icon: <Tablet size={13} /> },
            { id: 'mobile', label: '390px', icon: <Smartphone size={13} /> },
          ].map(v => (
            <button
              key={v.id}
              type="button"
              onClick={() => setViewport(v.id as any)}
              className={`h-7 px-2.5 rounded-md text-[11px] font-bold flex items-center gap-1 transition-all ${
                viewport === v.id ? 'bg-[#E5A93B] text-black' : 'text-white/70 hover:text-white'
              }`}
            >
              {v.icon}
              <span>{v.label}</span>
            </button>
          ))}
        </div>

        {/* Right History + Lifecycle Actions */}
        <div className="flex items-center gap-1.5 shrink-0">
          <button
            type="button"
            onClick={handleUndo}
            disabled={!canUndo}
            title="Deshacer (Ctrl+Z)"
            className="h-8 w-8 rounded-lg bg-[#12161B] border border-white/15 flex items-center justify-center text-white/80 hover:text-white disabled:opacity-35"
          >
            <Undo2 size={14} />
          </button>
          <button
            type="button"
            onClick={handleRedo}
            disabled={!canRedo}
            title="Rehacer (Ctrl+Shift+Z)"
            className="h-8 w-8 rounded-lg bg-[#12161B] border border-white/15 flex items-center justify-center text-white/80 hover:text-white disabled:opacity-35"
          >
            <Redo2 size={14} />
          </button>

          {isDirty && (
            <span className="hidden xl:inline-flex items-center gap-1.5 px-2.5 h-7 rounded-full bg-amber-500/15 border border-amber-500/40 text-amber-200 text-[10px] font-bold">
              <span className="w-1.5 h-1.5 rounded-full bg-amber-400 animate-pulse" />
              Borrador sin publicar
            </span>
          )}

          {isDirty && (
            <button
              type="button"
              onClick={() => {
                discardDraftChanges();
                showToast.success('Borrador descartado.');
              }}
              className="h-8 px-2.5 rounded-lg bg-[#12161B] hover:bg-white/10 border border-white/15 text-[11px] font-bold text-white/85"
            >
              Descartar
            </button>
          )}

          <button
            type="button"
            onClick={handlePublish}
            disabled={publishing}
            className="h-8 px-3 rounded-lg bg-[#E5A93B] hover:bg-[#FFC048] text-black font-black text-[11px] uppercase tracking-wider flex items-center gap-1.5 disabled:opacity-50"
          >
            {publishing ? <RefreshCw size={13} className="animate-spin" /> : <Check size={13} />}
            <span>Publicar Tema</span>
          </button>

          <button
            type="button"
            onClick={() => setSidebarOpen(v => !v)}
            title={sidebarOpen ? 'Ocultar inspector' : 'Mostrar inspector'}
            className="h-8 w-8 rounded-lg bg-[#12161B] border border-white/15 flex items-center justify-center text-white/80 hover:text-white"
          >
            {sidebarOpen ? <PanelRightClose size={14} /> : <PanelRightOpen size={14} />}
          </button>

          <button
            type="button"
            onClick={handleExit}
            title="Cerrar Editor"
            className="h-8 w-8 rounded-lg bg-[#12161B] hover:bg-red-500/20 border border-white/15 flex items-center justify-center text-white/80 hover:text-red-300"
          >
            <X size={14} />
          </button>
        </div>
      </header>

      {/* 2. Docked Collapsible Right Inspector Sidebar (360px Desktop / Bottom Drawer Mobile) */}
      {sidebarOpen && (
        <aside
          data-studio-ui="true"
          className="fixed z-[9998] bg-[#0B0D10]/95 backdrop-blur-2xl border-white/15 text-[#F4F6F0] flex flex-col shadow-2xl
                     bottom-0 left-0 right-0 max-h-[75dvh] rounded-t-2xl border-t
                     md:top-12 md:bottom-0 md:left-auto md:right-0 md:w-[360px] md:max-h-none md:rounded-none md:border-t-0 md:border-l"
        >
          {/* Sidebar Tabs */}
          <div className="p-2.5 border-b border-white/10 grid grid-cols-3 gap-1 bg-[#12161B]">
            {[
              { id: 'global', label: 'Global' },
              { id: 'section', label: selectedSectionKey ? 'Sección •' : 'Sección' },
              { id: 'style', label: 'Estilo' },
            ].map(t => (
              <button
                key={t.id}
                type="button"
                onClick={() => setActiveTab(t.id as any)}
                className={`min-h-[38px] rounded-lg text-xs font-bold transition-all ${
                  activeTab === t.id
                    ? 'bg-[#E5A93B] text-black'
                    : 'text-white/70 hover:text-white hover:bg-white/5'
                }`}
              >
                {t.label}
              </button>
            ))}
          </div>

          {/* Sidebar Body */}
          <div className="flex-1 overflow-y-auto studio-scroll p-4 space-y-5">
            {activeTab === 'global' && (
              <>
                <div className="space-y-2">
                  <span className="text-[10px] font-black uppercase tracking-wider text-[#E5A93B] flex items-center gap-1.5">
                    <Sparkles size={12} /> Presets Ejecutivos (1-Click)
                  </span>
                  <div className="grid grid-cols-2 gap-2">
                    {EXECUTIVE_PRESETS.map(p => (
                      <button
                        key={p.id}
                        type="button"
                        onClick={() =>
                          applyDraftWithHistory({
                            presetName: p.id,
                            bgPrimary: p.bgPrimary,
                            backgroundStart: p.bgPrimary,
                            backgroundEnd: p.bgPrimary,
                            bgSurface: p.bgSurface,
                            cardBackground: p.bgSurface,
                            accentPrimary: p.accentPrimary,
                            primaryColor: p.accentPrimary,
                            accentSecondary: p.accentSecondary,
                            secondaryColor: p.accentSecondary,
                            textPrimary: p.textPrimary,
                            textColor: p.textPrimary,
                            textMuted: p.textMuted,
                            headingColor: p.headingColor,
                            buttonBg: p.accentPrimary,
                            buttonText: getAccessibleTextColor(p.accentPrimary, p.bgPrimary),
                            fontHeading: p.fontHeading,
                            fontPreset: p.fontHeading,
                            fontBody: p.fontBody,
                            borderRadiusScale: p.borderRadiusScale,
                            surfaceStyle: p.surfaceStyle,
                            buttonVariant: p.buttonVariant,
                            themeMode: 'global',
                          })
                        }
                        className={`min-h-[44px] p-2.5 rounded-xl border text-left flex items-center gap-2 text-[11px] font-bold transition-all ${
                          theme.presetName === p.id
                            ? 'border-[#E5A93B] bg-[#E5A93B]/15'
                            : 'border-white/10 bg-[#12161B] hover:border-white/25'
                        }`}
                      >
                        <span
                          className="w-4 h-4 rounded-full border border-white/25 shrink-0"
                          style={{ backgroundColor: p.accentPrimary }}
                        />
                        <span className="truncate">{p.name}</span>
                      </button>
                    ))}
                  </div>
                </div>

                <div className="space-y-2.5">
                  {[
                    { label: 'Fondo Principal', key: 'bgPrimary', val: bgPrimary },
                    { label: 'Superficie / Tarjetas', key: 'bgSurface', val: bgSurface },
                    { label: 'Color de Títulos', key: 'headingColor', val: headingColor },
                    { label: 'Texto Principal', key: 'textPrimary', val: textPrimary },
                    { label: 'Texto Secundario', key: 'textMuted', val: textMuted },
                    { label: 'Acento Primario', key: 'accentPrimary', val: accentPrimary },
                    { label: 'Acento Secundario', key: 'accentSecondary', val: accentSecondary },
                  ].map(c => (
                    <div key={c.key} className="flex items-center justify-between gap-2">
                      <label className="text-xs font-medium text-white/85">{c.label}</label>
                      <div className="flex items-center gap-1.5">
                        <input
                          type="color"
                          value={isValidHexColor(c.val) ? c.val : '#000000'}
                          onChange={e => updateColor(c.key, e.target.value.toUpperCase())}
                          className="w-9 h-9 rounded-lg bg-transparent border-0 cursor-pointer"
                        />
                        <input
                          type="text"
                          value={c.val}
                          onChange={e => updateColor(c.key, e.target.value)}
                          className="w-24 min-h-[36px] bg-[#12161B] border border-white/15 rounded-lg px-2 text-xs font-mono text-white"
                        />
                      </div>
                    </div>
                  ))}
                </div>

                <div className="space-y-2 pt-2 border-t border-white/10">
                  <div
                    className={`flex items-center justify-between px-3 py-2 rounded-xl border text-[11px] ${
                      textBgLevel === 'AA' || textBgLevel === 'AAA'
                        ? 'bg-emerald-500/10 border-emerald-500/30 text-emerald-200'
                        : 'bg-amber-500/15 border-amber-500/40 text-amber-200'
                    }`}
                  >
                    <span className="flex items-center gap-1.5 font-medium">
                      {textBgLevel === 'AA' || textBgLevel === 'AAA' ? (
                        <ShieldCheck size={14} />
                      ) : (
                        <AlertTriangle size={14} />
                      )}
                      Texto vs Fondo
                    </span>
                    <span className="font-mono font-bold">
                      {textBgRatio.toFixed(1)}:1 • {textBgLevel}
                    </span>
                  </div>

                  <div
                    className={`flex items-center justify-between px-3 py-2 rounded-xl border text-[11px] ${
                      headingBgLevel === 'AA' || headingBgLevel === 'AAA'
                        ? 'bg-emerald-500/10 border-emerald-500/30 text-emerald-200'
                        : 'bg-amber-500/15 border-amber-500/40 text-amber-200'
                    }`}
                  >
                    <span className="flex items-center gap-1.5 font-medium">
                      {headingBgLevel === 'AA' || headingBgLevel === 'AAA' ? (
                        <ShieldCheck size={14} />
                      ) : (
                        <AlertTriangle size={14} />
                      )}
                      Títulos vs Fondo
                    </span>
                    <span className="font-mono font-bold">
                      {headingBgRatio.toFixed(1)}:1 • {headingBgLevel}
                    </span>
                  </div>
                </div>
              </>
            )}

            {activeTab === 'section' && (
              <div className="space-y-4">
                {!selectedSectionKey ? (
                  <div className="p-4 rounded-xl bg-[#12161B] border border-white/10 text-xs text-white/75 space-y-3">
                    <p>
                      Activa <strong>Inspeccionar</strong> en la barra superior y haz clic sobre cualquier bloque de la página para personalizar sus colores de forma aislada.
                    </p>
                    <button
                      type="button"
                      onClick={() => setInspectMode(true)}
                      className="w-full min-h-[44px] rounded-xl bg-[#E5A93B] text-black font-black text-xs uppercase tracking-wider flex items-center justify-center gap-2"
                    >
                      <Crosshair size={14} /> Activar Modo Inspección
                    </button>
                  </div>
                ) : (
                  <>
                    <div className="p-3 rounded-xl bg-[#12161B] border border-[#E5A93B]/30 flex items-center justify-between">
                      <div>
                        <div className="text-[10px] uppercase tracking-wider text-white/55 font-bold">
                          Sección Activa
                        </div>
                        <div className="text-sm font-black text-[#E5A93B]">
                          {SECTION_LABELS[selectedSectionKey] || selectedSectionKey}
                        </div>
                      </div>
                      <button
                        type="button"
                        onClick={() => handleRestoreSectionToGlobal(selectedSectionKey)}
                        className="min-h-[36px] px-2.5 rounded-lg bg-white/5 hover:bg-white/10 border border-white/15 text-[11px] font-bold text-white/85 flex items-center gap-1"
                      >
                        <RotateCcw size={12} /> Restaurar al Global
                      </button>
                    </div>

                    <div className="space-y-3">
                      {[
                        { label: 'Fondo de sección', key: 'bg_color', fallback: bgSurface },
                        { label: 'Títulos de sección', key: 'heading_color', fallback: headingColor },
                        { label: 'Texto de sección', key: 'text_color', fallback: textPrimary },
                        { label: 'Botón de sección', key: 'button_bg', fallback: buttonBg },
                        { label: 'Degradado Fin Botón', key: 'button_bg_end', fallback: buttonBgEnd },
                      ].map(f => {
                        const secVal =
                          (theme.sectionThemes?.[selectedSectionKey] as any)?.[f.key] || f.fallback;
                        return (
                          <div key={f.key} className="flex items-center justify-between gap-2">
                            <label className="text-xs font-medium text-white/85">{f.label}</label>
                            <div className="flex items-center gap-1.5">
                              <input
                                type="color"
                                value={isValidHexColor(secVal) ? secVal : '#000000'}
                                onChange={e => {
                                  const val = e.target.value.toUpperCase();
                                  if (f.key === 'button_bg_end') {
                                    const current = theme.sectionThemes?.[selectedSectionKey] || {};
                                    applyDraftWithHistory({
                                      themeMode: 'section',
                                      sectionThemes: {
                                        ...(theme.sectionThemes || {}),
                                        [selectedSectionKey]: {
                                          ...current,
                                          button_bg_end: val,
                                          button_style: 'GRADIENT',
                                        },
                                      },
                                    });
                                  } else {
                                    updateSectionOverride(selectedSectionKey, f.key, val);
                                  }
                                }}
                                className="w-9 h-9 rounded-lg bg-transparent border-0 cursor-pointer"
                              />
                              <input
                                type="text"
                                value={secVal}
                                onChange={e =>
                                  updateSectionOverride(selectedSectionKey, f.key, e.target.value)
                                }
                                className="w-24 min-h-[36px] bg-[#12161B] border border-white/15 rounded-lg px-2 text-xs font-mono text-white"
                              />
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  </>
                )}
              </div>
            )}

            {activeTab === 'style' && (
              <div className="space-y-4">
                <div className="px-3 py-2 rounded-xl bg-[#12161B] border border-white/10 flex items-center justify-between text-xs">
                  <span className="text-white/65">Esquema detectado:</span>
                  <span className="font-bold text-[#E5A93B]">{schemeLabel}</span>
                </div>

                <div>
                  <label className="block text-[10px] font-bold uppercase text-white/70 mb-1.5">
                    Tipografía Títulos
                  </label>
                  <select
                    value={theme.fontHeading || 'cormorant'}
                    onChange={e =>
                      applyDraftWithHistory({
                        fontHeading: e.target.value,
                        fontPreset: e.target.value,
                      })
                    }
                    className="w-full min-h-[44px] bg-[#12161B] border border-white/15 rounded-xl px-3 text-xs font-bold text-white"
                  >
                    <option value="cormorant">Cormorant Garamond</option>
                    <option value="outfit">Outfit</option>
                    <option value="cinzel">Cinzel</option>
                    <option value="syne">Syne</option>
                  </select>
                </div>

                <div>
                  <label className="block text-[10px] font-bold uppercase text-white/70 mb-1.5">
                    Tipografía Cuerpo
                  </label>
                  <select
                    value={theme.fontBody || 'outfit'}
                    onChange={e => applyDraftWithHistory({ fontBody: e.target.value })}
                    className="w-full min-h-[44px] bg-[#12161B] border border-white/15 rounded-xl px-3 text-xs font-bold text-white"
                  >
                    <option value="outfit">Outfit</option>
                    <option value="inter">Inter</option>
                    <option value="dm-sans">DM Sans</option>
                    <option value="plus-jakarta">Plus Jakarta Sans</option>
                  </select>
                </div>

                <div>
                  <label className="block text-[10px] font-bold uppercase text-white/70 mb-1.5">
                    Radio de Bordes
                  </label>
                  <div className="grid grid-cols-2 gap-2">
                    {(['sharp', 'modern', 'soft', 'pill'] as BorderRadiusScale[]).map(r => (
                      <button
                        key={r}
                        type="button"
                        onClick={() => applyDraftWithHistory({ borderRadiusScale: r })}
                        className={`min-h-[44px] rounded-xl border text-xs font-bold capitalize ${
                          theme.borderRadiusScale === r
                            ? 'bg-[#E5A93B] text-black border-[#E5A93B]'
                            : 'bg-[#12161B] text-white/75 border-white/15'
                        }`}
                      >
                        {r}
                      </button>
                    ))}
                  </div>
                </div>

                <div>
                  <label className="block text-[10px] font-bold uppercase text-white/70 mb-1.5">
                    Intensidad de Superficie / Glass
                  </label>
                  <select
                    value={theme.surfaceStyle || 'glass_subtle'}
                    onChange={e =>
                      applyDraftWithHistory({ surfaceStyle: e.target.value as SurfaceStyle })
                    }
                    className="w-full min-h-[44px] bg-[#12161B] border border-white/15 rounded-xl px-3 text-xs font-bold text-white"
                  >
                    <option value="solid">Sólido (Sin desenfoque)</option>
                    <option value="glass_subtle">Glass Sutil (12px)</option>
                    <option value="glass_deep">Glass Profundo (24px)</option>
                  </select>
                </div>

                <div>
                  <label className="block text-[10px] font-bold uppercase text-white/70 mb-1.5">
                    Personalización de Botones
                  </label>
                  <div className="p-3 rounded-xl bg-[#12161B] border border-white/10 space-y-3">
                    <div className="space-y-2">
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs text-white/80">Fondo Botón</span>
                        <div className="flex items-center gap-1.5">
                          <input
                            type="color"
                            value={isValidHexColor(buttonBg) ? buttonBg : '#E5A93B'}
                            onChange={e => {
                              const val = e.target.value.toUpperCase();
                              applyDraftWithHistory({
                                buttonBg: val,
                                buttonText: getAccessibleTextColor(val, bgPrimary),
                              });
                            }}
                            className="w-8 h-8 rounded bg-transparent border-0 cursor-pointer"
                          />
                          <input
                            type="text"
                            value={buttonBg}
                            onChange={e => applyDraftWithHistory({ buttonBg: e.target.value })}
                            className="w-24 min-h-[34px] bg-[#0B0D10] border border-white/15 rounded-lg px-2 text-xs font-mono text-white"
                          />
                        </div>
                      </div>

                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs text-white/80">Degradado Fin</span>
                        <div className="flex items-center gap-1.5">
                          <input
                            type="color"
                            value={isValidHexColor(buttonBgEnd) ? buttonBgEnd : '#22A6B7'}
                            onChange={e =>
                              applyDraftWithHistory({
                                buttonBgEnd: e.target.value.toUpperCase(),
                                buttonStyle: 'GRADIENT',
                              })
                            }
                            className="w-8 h-8 rounded bg-transparent border-0 cursor-pointer"
                          />
                          <input
                            type="text"
                            value={buttonBgEnd}
                            onChange={e =>
                              applyDraftWithHistory({
                                buttonBgEnd: e.target.value,
                                buttonStyle: 'GRADIENT',
                              })
                            }
                            className="w-24 min-h-[34px] bg-[#0B0D10] border border-white/15 rounded-lg px-2 text-xs font-mono text-white"
                          />
                        </div>
                      </div>

                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs text-white/80">Texto Botón</span>
                        <div className="flex items-center gap-1.5">
                          <input
                            type="color"
                            value={isValidHexColor(buttonText) ? buttonText : '#080C0A'}
                            onChange={e =>
                              applyDraftWithHistory({ buttonText: e.target.value.toUpperCase() })
                            }
                            className="w-8 h-8 rounded bg-transparent border-0 cursor-pointer"
                          />
                          <input
                            type="text"
                            value={buttonText}
                            onChange={e => applyDraftWithHistory({ buttonText: e.target.value })}
                            className="w-24 min-h-[34px] bg-[#0B0D10] border border-white/15 rounded-lg px-2 text-xs font-mono text-white"
                          />
                        </div>
                      </div>
                    </div>

                    <div>
                      <span className="block text-[10px] font-bold uppercase text-white/60 mb-1.5">
                        Forma
                      </span>
                      <div className="grid grid-cols-3 gap-1.5">
                        {BUTTON_SHAPE_ITEMS.map(s => (
                          <button
                            key={s.id}
                            type="button"
                            onClick={() => applyDraftWithHistory({ buttonShape: s.id })}
                            className={`min-h-[40px] px-2 rounded-lg border text-[11px] font-bold flex flex-col items-center justify-center gap-1 ${
                              buttonShape === s.id
                                ? 'bg-[#E5A93B] text-black border-[#E5A93B]'
                                : 'bg-[#0B0D10] text-white/80 border-white/15'
                            }`}
                          >
                            <span
                              className="w-6 h-2.5 border border-current"
                              style={{
                                borderRadius: s.radius,
                                clipPath:
                                  s.id === 'CHAMFERED'
                                    ? 'polygon(4px 0, 100% 0, 100% calc(100% - 4px), calc(100% - 4px) 100%, 0 100%, 0 4px)'
                                    : undefined,
                              }}
                            />
                            <span>{s.label}</span>
                          </button>
                        ))}
                      </div>
                    </div>

                    <div>
                      <span className="block text-[10px] font-bold uppercase text-white/60 mb-1.5">
                        Estilo Visual
                      </span>
                      <div className="grid grid-cols-3 gap-1.5">
                        {BUTTON_STYLE_ITEMS.map(st => (
                          <button
                            key={st.id}
                            type="button"
                            onClick={() => applyDraftWithHistory({ buttonStyle: st.id })}
                            className={`min-h-[38px] px-2 rounded-lg border text-[11px] font-bold ${
                              buttonStyle === st.id
                                ? 'bg-[#E5A93B] text-black border-[#E5A93B]'
                                : 'bg-[#0B0D10] text-white/80 border-white/15'
                            }`}
                          >
                            {st.label}
                          </button>
                        ))}
                      </div>
                    </div>

                    <div>
                      <span className="block text-[10px] font-bold uppercase text-white/60 mb-1.5">
                        Animación
                      </span>
                      <div className="grid grid-cols-3 gap-1.5">
                        {BUTTON_ANIM_ITEMS.map(an => (
                          <button
                            key={an.id}
                            type="button"
                            onClick={() => applyDraftWithHistory({ buttonAnimation: an.id })}
                            className={`min-h-[38px] px-2 rounded-lg border text-[11px] font-bold ${
                              buttonAnimation === an.id
                                ? 'bg-[#E5A93B] text-black border-[#E5A93B]'
                                : 'bg-[#0B0D10] text-white/80 border-white/15'
                            }`}
                          >
                            {an.label}
                          </button>
                        ))}
                      </div>
                    </div>
                  </div>
                </div>
              </div>
            )}
          </div>
        </aside>
      )}
    </>
  );
};

export default LiveThemeOverlay;
