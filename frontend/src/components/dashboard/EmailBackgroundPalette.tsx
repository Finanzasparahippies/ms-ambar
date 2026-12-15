import React from 'react';
import { AlertTriangle, CheckCircle2, Palette, RotateCcw } from 'lucide-react';
import {
  EMAIL_BG_PRESETS,
  getContrastBadge,
  getTemplatePresetColors,
  isLightColor,
  isValidHexColor,
  normalizeHex,
} from '../../lib/emailContrast';

interface EmailBackgroundPaletteProps {
  templateType: string;
  emailBgColor: string;
  cardBgColor: string;
  bodyTextColor?: string;
  onChangeEmailBg: (hex: string) => void;
  onChangeCardBg: (hex: string) => void;
}

export const EmailBackgroundPalette: React.FC<EmailBackgroundPaletteProps> = ({
  templateType,
  emailBgColor,
  cardBgColor,
  bodyTextColor,
  onChangeEmailBg,
  onChangeCardBg,
}) => {
  const preset = getTemplatePresetColors(templateType);
  const effectiveEmailBg = isValidHexColor(emailBgColor) ? emailBgColor : preset.emailBg;
  const effectiveCardBg = isValidHexColor(cardBgColor) ? cardBgColor : preset.cardBg;
  const effectiveTextColor =
    bodyTextColor && isValidHexColor(bodyTextColor)
      ? bodyTextColor
      : isLightColor(effectiveCardBg)
        ? '#1A1A1E'
        : '#F4F6F0';

  const contrast = getContrastBadge(effectiveTextColor, effectiveCardBg);

  const handleHexInput = (raw: string, setter: (val: string) => void) => {
    const val = raw.startsWith('#') ? raw : `#${raw}`;
    setter(val.slice(0, 7));
  };

  return (
    <div className="space-y-4 border-t border-white/10 pt-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Palette size={14} className="text-amber-honey" />
          <label className="text-[9px] text-[#F4F6F0]/80 uppercase tracking-widest font-black">
            Paleta de Fondo del Correo (Independiente del Tema)
          </label>
        </div>

        {(emailBgColor || cardBgColor) && (
          <button
            type="button"
            onClick={() => {
              onChangeEmailBg('');
              onChangeCardBg('');
            }}
            className="inline-flex items-center gap-1.5 min-h-[36px] px-3 py-1.5 rounded-xl bg-white/5 hover:bg-white/10 border border-white/10 text-[9px] font-black uppercase tracking-wider text-[#F4F6F0]/70 hover:text-[#F4F6F0] transition-colors"
          >
            <RotateCcw size={11} />
            Usar plantilla base
          </button>
        )}
      </div>

      <p className="text-[10px] text-[#F4F6F0]/50 leading-relaxed">
        El color elegido aquí se compila como hex explícito (<code className="text-amber-honey">bgcolor</code> + inline CSS) para Gmail, Outlook y Apple Mail sin depender del modo oscuro/claro del sistema.
      </p>

      {/* Curated Swatches */}
      <div className="grid grid-cols-2 sm:grid-cols-3 gap-2.5">
        {EMAIL_BG_PRESETS.map((swatch) => {
          const isSelected =
            normalizeHex(emailBgColor) === swatch.emailBg &&
            normalizeHex(cardBgColor) === swatch.cardBg;

          return (
            <button
              key={swatch.id}
              type="button"
              onClick={() => {
                onChangeEmailBg(swatch.emailBg);
                onChangeCardBg(swatch.cardBg);
              }}
              className={`min-h-[48px] p-2.5 rounded-2xl border text-left transition-all flex items-center gap-2.5 ${
                isSelected
                  ? 'border-amber-honey bg-amber-honey/10 ring-1 ring-amber-honey'
                  : 'border-white/10 bg-white/[0.03] hover:bg-white/[0.07]'
              }`}
            >
              <span
                className="w-7 h-7 rounded-xl border border-white/20 shrink-0 flex items-center justify-center shadow-inner"
                style={{ backgroundColor: swatch.emailBg }}
              >
                <span
                  className="w-3.5 h-3.5 rounded-md border border-black/20"
                  style={{ backgroundColor: swatch.cardBg }}
                />
              </span>
              <span className="min-w-0">
                <span className="block text-[10px] font-black text-[#F4F6F0] truncate">
                  {swatch.name}
                </span>
                <span className="block text-[8px] font-bold text-[#F4F6F0]/45 truncate">
                  {swatch.emailBg}
                </span>
              </span>
            </button>
          );
        })}
      </div>

      {/* Custom HEX Pickers */}
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-1">
        {/* Outer Canvas */}
        <div className="p-3 rounded-2xl bg-white/[0.03] border border-white/10 space-y-2">
          <span className="block text-[9px] font-black uppercase tracking-widest text-[#F4F6F0]/60">
            Lienzo Exterior (Body)
          </span>
          <div className="flex items-center gap-2.5">
            <input
              type="color"
              aria-label="Color de fondo exterior del correo"
              value={effectiveEmailBg}
              onChange={(e) => onChangeEmailBg(e.target.value.toUpperCase())}
              className="w-11 h-11 rounded-xl bg-transparent border border-white/15 cursor-pointer shrink-0 p-0.5"
            />
            <input
              type="text"
              value={emailBgColor || effectiveEmailBg}
              onChange={(e) => handleHexInput(e.target.value, onChangeEmailBg)}
              placeholder="#0A0A0A"
              maxLength={7}
              className={`w-full min-h-[44px] px-3 py-2 rounded-xl bg-black/30 border text-xs font-mono font-bold uppercase outline-none transition-colors ${
                emailBgColor && !isValidHexColor(emailBgColor)
                  ? 'border-red-500 text-red-400'
                  : 'border-white/10 text-[#F4F6F0] focus:border-amber-honey'
              }`}
            />
          </div>
        </div>

        {/* Inner Card */}
        <div className="p-3 rounded-2xl bg-white/[0.03] border border-white/10 space-y-2">
          <span className="block text-[9px] font-black uppercase tracking-widest text-[#F4F6F0]/60">
            Contenedor Interior (Tarjeta)
          </span>
          <div className="flex items-center gap-2.5">
            <input
              type="color"
              aria-label="Color de fondo interior de la tarjeta del correo"
              value={effectiveCardBg}
              onChange={(e) => onChangeCardBg(e.target.value.toUpperCase())}
              className="w-11 h-11 rounded-xl bg-transparent border border-white/15 cursor-pointer shrink-0 p-0.5"
            />
            <input
              type="text"
              value={cardBgColor || effectiveCardBg}
              onChange={(e) => handleHexInput(e.target.value, onChangeCardBg)}
              placeholder="#FFFFFF"
              maxLength={7}
              className={`w-full min-h-[44px] px-3 py-2 rounded-xl bg-black/30 border text-xs font-mono font-bold uppercase outline-none transition-colors ${
                cardBgColor && !isValidHexColor(cardBgColor)
                  ? 'border-red-500 text-red-400'
                  : 'border-white/10 text-[#F4F6F0] focus:border-amber-honey'
              }`}
            />
          </div>
        </div>
      </div>

      {/* WCAG Contrast Guard Badge */}
      <div
        className={`flex items-center justify-between gap-3 px-3.5 py-2.5 rounded-xl border text-[10px] font-bold ${
          contrast.level === 'LOW'
            ? 'bg-amber-500/10 border-amber-500/40 text-amber-300'
            : 'bg-emerald-500/10 border-emerald-500/30 text-emerald-300'
        }`}
      >
        <div className="flex items-center gap-2">
          {contrast.level === 'LOW' ? (
            <AlertTriangle size={14} className="shrink-0 text-amber-400" />
          ) : (
            <CheckCircle2 size={14} className="shrink-0 text-emerald-400" />
          )}
          <span>Contraste WCAG Texto / Tarjeta: {contrast.label}</span>
        </div>
        <span className="px-2 py-0.5 rounded-md bg-black/30 text-[9px] font-black uppercase tracking-wider shrink-0">
          {contrast.level}
        </span>
      </div>
    </div>
  );
};
