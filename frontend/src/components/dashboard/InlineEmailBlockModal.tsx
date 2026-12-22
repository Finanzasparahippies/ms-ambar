import React, { useState } from 'react';
import { X, Image as ImageIcon, MousePointerClick, Check } from 'lucide-react';
import { CampaignTemplateImage } from '../../types';

interface InlineEmailBlockModalProps {
  mode: 'image' | 'button' | null;
  templateImages: CampaignTemplateImage[];
  resolveMediaUrl: (url?: string | null) => string;
  onClose: () => void;
  onInsertHtml: (html: string) => void;
}

const BUTTON_PRESETS = [
  { label: 'Ámbar', bg: '#E5A93B', text: '#080C0A' },
  { label: 'Obsidian', bg: '#111113', text: '#FFFFFF' },
  { label: 'Marfil', bg: '#FAF7F2', text: '#111113' },
  { label: 'Esmeralda', bg: '#10B981', text: '#06281E' },
];

const sanitizeSafeUrl = (raw: string, fallback = ''): string => {
  const trimmed = raw.trim();
  if (!trimmed) return fallback;
  const lower = trimmed.toLowerCase();
  if (lower.startsWith('javascript:') || lower.startsWith('vbscript:') || lower.startsWith('data:')) {
    return fallback;
  }
  if (trimmed.startsWith('/') || trimmed.startsWith('#') || /^https?:\/\//i.test(trimmed) || /^mailto:/i.test(trimmed)) {
    return trimmed;
  }
  return `https://${trimmed}`;
};

export const InlineEmailBlockModal: React.FC<InlineEmailBlockModalProps> = ({
  mode,
  templateImages,
  resolveMediaUrl,
  onClose,
  onInsertHtml,
}) => {
  // Image state
  const [imgUrl, setImgUrl] = useState('');
  const [imgWidth, setImgWidth] = useState<'25%' | '50%' | '75%' | '100%'>('100%');
  const [imgAlign, setImgAlign] = useState<'left' | 'center' | 'right'>('center');
  const [imgRadius, setImgRadius] = useState<'0px' | '12px' | '24px' | '9999px'>('12px');
  const [imgAlt, setImgAlt] = useState('');
  const [imgLink, setImgLink] = useState('');

  // Button state
  const [btnText, setBtnText] = useState('Descubrir Más');
  const [btnUrl, setBtnUrl] = useState('https://msambar.com');
  const [btnBg, setBtnBg] = useState('#E5A93B');
  const [btnColor, setBtnColor] = useState('#080C0A');
  const [btnAlign, setBtnAlign] = useState<'left' | 'center' | 'right'>('center');
  const [btnRadius, setBtnRadius] = useState<'8px' | '14px' | '9999px'>('14px');
  const [btnFullWidth, setBtnFullWidth] = useState(false);

  if (!mode) return null;

  const handleInsertImage = (e: React.FormEvent) => {
    e.preventDefault();
    const cleanedUrl = sanitizeSafeUrl(imgUrl);
    if (!cleanedUrl) return;
    const safeAlt = (imgAlt || 'Imagen Ms Ambar').replace(/"/g, '&quot;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
    const safeLink = imgLink.trim() ? sanitizeSafeUrl(imgLink, '') : '';
    const marginStyle =
      imgAlign === 'center' ? '0 auto' : imgAlign === 'right' ? '0 0 0 auto' : '0 auto 0 0';
    const imgTag = `<img class="email-inline-img" src="${cleanedUrl}" alt="${safeAlt}" style="width:${imgWidth}; max-width:100%; height:auto; border-radius:${imgRadius}; display:block; margin:${marginStyle}; border:1px solid rgba(255,255,255,0.08);" />`;
    const inner = safeLink
      ? `<a href="${safeLink}" target="_blank" rel="noopener noreferrer" style="text-decoration:none; display:block;">${imgTag}</a>`
      : imgTag;
    const blockHtml = `<div data-inline-block="true" style="text-align:${imgAlign}; margin:18px 0; width:100%; max-width:100%; box-sizing:border-box;">${inner}</div><p><br/></p>`;
    onInsertHtml(blockHtml);
    onClose();
  };

  const handleInsertButton = (e: React.FormEvent) => {
    e.preventDefault();
    const text = (btnText.trim() || 'Ver Más').replace(/</g, '&lt;').replace(/>/g, '&gt;');
    const href = sanitizeSafeUrl(btnUrl, '#');
    const displayStyle = btnFullWidth ? 'block' : 'inline-block';
    const widthStyle = btnFullWidth ? 'width:100%; box-sizing:border-box;' : '';
    const blockHtml = `<div data-inline-block="true" style="text-align:${btnAlign}; margin:22px 0; width:100%; max-width:100%; box-sizing:border-box;"><a href="${href}" target="_blank" rel="noopener noreferrer" style="display:${displayStyle}; ${widthStyle} background-color:${btnBg}; color:${btnColor}; padding:14px 28px; border-radius:${btnRadius}; font-size:13px; font-weight:800; text-decoration:none; text-transform:uppercase; letter-spacing:1.2px; text-align:center; box-shadow:0 6px 18px rgba(0,0,0,0.22);">${text}</a></div><p><br/></p>`;
    onInsertHtml(blockHtml);
    onClose();
  };

  return (
    <div
      onClick={onClose}
      className="fixed inset-0 z-[260] bg-black/75 backdrop-blur-md flex items-center justify-center p-4"
    >
      <div
        onClick={(e) => e.stopPropagation()}
        className="w-full max-w-lg rounded-3xl border border-white/15 bg-[#0E110F] text-[#F4F6F0] p-6 space-y-5 shadow-2xl max-h-[90vh] overflow-y-auto custom-scroll"
      >
        <div className="flex items-center justify-between border-b border-white/10 pb-3">
          <div className="flex items-center gap-2.5">
            {mode === 'image' ? (
              <ImageIcon size={18} className="text-amber-honey" />
            ) : (
              <MousePointerClick size={18} className="text-amber-honey" />
            )}
            <h3 className="text-xs font-black uppercase tracking-widest">
              {mode === 'image' ? 'Insertar Imagen Editable en el Cuerpo' : 'Insertar Botón CTA en el Cuerpo'}
            </h3>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="w-9 h-9 rounded-xl bg-white/5 hover:bg-white/10 flex items-center justify-center text-[#F4F6F0]/60 hover:text-white"
          >
            <X size={16} />
          </button>
        </div>

        {mode === 'image' ? (
          <form onSubmit={handleInsertImage} className="space-y-4">
            <div className="space-y-1.5">
              <label className="text-[10px] font-black uppercase tracking-wider text-[#F4F6F0]/60">
                URL de la Imagen (HTTPS)
              </label>
              <input
                type="url"
                required
                value={imgUrl}
                onChange={(e) => setImgUrl(e.target.value)}
                placeholder="https://res.cloudinary.com/..."
                className="w-full min-h-[44px] px-3.5 py-2 rounded-xl bg-black/40 border border-white/10 text-xs focus:border-amber-honey outline-none"
              />
            </div>

            {templateImages.length > 0 && (
              <div className="space-y-1.5">
                <label className="text-[10px] font-black uppercase tracking-wider text-[#F4F6F0]/60">
                  O selecciona de tu Biblioteca
                </label>
                <div className="flex gap-2 overflow-x-auto pb-1 custom-scroll">
                  {templateImages.slice(0, 10).map((tpl) => {
                    const resolved = resolveMediaUrl(tpl.image);
                    return (
                      <button
                        key={tpl.id}
                        type="button"
                        onClick={() => setImgUrl(resolved)}
                        className={`w-14 h-14 rounded-xl overflow-hidden border shrink-0 transition-all ${
                          imgUrl === resolved ? 'border-amber-honey ring-2 ring-amber-honey' : 'border-white/15 opacity-75 hover:opacity-100'
                        }`}
                      >
                        <img src={resolved} alt="Plantilla" className="w-full h-full object-cover" />
                      </button>
                    );
                  })}
                </div>
              </div>
            )}

            <div className="grid grid-cols-3 gap-3">
              <div className="space-y-1">
                <label className="text-[9px] font-black uppercase tracking-wider text-[#F4F6F0]/60">Ancho</label>
                <select
                  value={imgWidth}
                  onChange={(e) => setImgWidth(e.target.value as any)}
                  className="w-full min-h-[42px] px-2.5 rounded-xl bg-black/40 border border-white/10 text-xs [color-scheme:dark]"
                >
                  <option value="100%">100% (Completo)</option>
                  <option value="75%">75%</option>
                  <option value="50%">50%</option>
                  <option value="25%">25%</option>
                </select>
              </div>
              <div className="space-y-1">
                <label className="text-[9px] font-black uppercase tracking-wider text-[#F4F6F0]/60">Alineación</label>
                <select
                  value={imgAlign}
                  onChange={(e) => setImgAlign(e.target.value as any)}
                  className="w-full min-h-[42px] px-2.5 rounded-xl bg-black/40 border border-white/10 text-xs [color-scheme:dark]"
                >
                  <option value="center">Centro</option>
                  <option value="left">Izquierda</option>
                  <option value="right">Derecha</option>
                </select>
              </div>
              <div className="space-y-1">
                <label className="text-[9px] font-black uppercase tracking-wider text-[#F4F6F0]/60">Borde</label>
                <select
                  value={imgRadius}
                  onChange={(e) => setImgRadius(e.target.value as any)}
                  className="w-full min-h-[42px] px-2.5 rounded-xl bg-black/40 border border-white/10 text-xs [color-scheme:dark]"
                >
                  <option value="0px">Recto (0px)</option>
                  <option value="12px">Suave (12px)</option>
                  <option value="24px">Editorial (24px)</option>
                  <option value="9999px">Circular</option>
                </select>
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <input
                type="text"
                value={imgAlt}
                onChange={(e) => setImgAlt(e.target.value)}
                placeholder="Texto alternativo (Alt)"
                className="w-full min-h-[42px] px-3 rounded-xl bg-black/40 border border-white/10 text-xs outline-none focus:border-amber-honey"
              />
              <input
                type="url"
                value={imgLink}
                onChange={(e) => setImgLink(e.target.value)}
                placeholder="Enlace al hacer clic (opcional)"
                className="w-full min-h-[42px] px-3 rounded-xl bg-black/40 border border-white/10 text-xs outline-none focus:border-amber-honey"
              />
            </div>

            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={onClose}
                className="min-h-[44px] px-4 rounded-xl bg-white/5 hover:bg-white/10 text-xs font-bold"
              >
                Cancelar
              </button>
              <button
                type="submit"
                className="min-h-[44px] px-5 rounded-xl bg-amber-honey text-[#080C0A] text-xs font-black uppercase tracking-wider inline-flex items-center gap-1.5"
              >
                <Check size={14} /> Insertar Imagen
              </button>
            </div>
          </form>
        ) : (
          <form onSubmit={handleInsertButton} className="space-y-4">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div className="space-y-1">
                <label className="text-[9px] font-black uppercase tracking-wider text-[#F4F6F0]/60">Texto del Botón</label>
                <input
                  type="text"
                  required
                  value={btnText}
                  onChange={(e) => setBtnText(e.target.value)}
                  className="w-full min-h-[44px] px-3 rounded-xl bg-black/40 border border-white/10 text-xs outline-none focus:border-amber-honey"
                />
              </div>
              <div className="space-y-1">
                <label className="text-[9px] font-black uppercase tracking-wider text-[#F4F6F0]/60">Enlace (URL)</label>
                <input
                  type="url"
                  required
                  value={btnUrl}
                  onChange={(e) => setBtnUrl(e.target.value)}
                  className="w-full min-h-[44px] px-3 rounded-xl bg-black/40 border border-white/10 text-xs outline-none focus:border-amber-honey"
                />
              </div>
            </div>

            <div className="flex flex-wrap gap-2">
              {BUTTON_PRESETS.map((p) => (
                <button
                  key={p.label}
                  type="button"
                  onClick={() => {
                    setBtnBg(p.bg);
                    setBtnColor(p.text);
                  }}
                  className="px-3 py-1.5 rounded-lg border border-white/15 text-[10px] font-black uppercase tracking-wider flex items-center gap-1.5"
                  style={{ backgroundColor: p.bg, color: p.text }}
                >
                  {p.label}
                </button>
              ))}
            </div>

            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
              <div className="space-y-1">
                <label className="text-[9px] font-black uppercase tracking-wider text-[#F4F6F0]/60">Fondo</label>
                <input
                  type="color"
                  value={btnBg}
                  onChange={(e) => setBtnBg(e.target.value.toUpperCase())}
                  className="w-full h-10 rounded-xl bg-black/40 border border-white/10 p-1 cursor-pointer"
                />
              </div>
              <div className="space-y-1">
                <label className="text-[9px] font-black uppercase tracking-wider text-[#F4F6F0]/60">Texto</label>
                <input
                  type="color"
                  value={btnColor}
                  onChange={(e) => setBtnColor(e.target.value.toUpperCase())}
                  className="w-full h-10 rounded-xl bg-black/40 border border-white/10 p-1 cursor-pointer"
                />
              </div>
              <div className="space-y-1">
                <label className="text-[9px] font-black uppercase tracking-wider text-[#F4F6F0]/60">Alineación</label>
                <select
                  value={btnAlign}
                  onChange={(e) => setBtnAlign(e.target.value as any)}
                  className="w-full h-10 px-2 rounded-xl bg-black/40 border border-white/10 text-xs [color-scheme:dark]"
                >
                  <option value="center">Centro</option>
                  <option value="left">Izquierda</option>
                  <option value="right">Derecha</option>
                </select>
              </div>
              <div className="space-y-1">
                <label className="text-[9px] font-black uppercase tracking-wider text-[#F4F6F0]/60">Radio</label>
                <select
                  value={btnRadius}
                  onChange={(e) => setBtnRadius(e.target.value as any)}
                  className="w-full h-10 px-2 rounded-xl bg-black/40 border border-white/10 text-xs [color-scheme:dark]"
                >
                  <option value="8px">8px</option>
                  <option value="14px">14px</option>
                  <option value="9999px">Pill</option>
                </select>
              </div>
            </div>

            <label className="flex items-center gap-2 text-xs text-[#F4F6F0]/80 cursor-pointer">
              <input
                type="checkbox"
                checked={btnFullWidth}
                onChange={(e) => setBtnFullWidth(e.target.checked)}
                className="rounded border-white/20"
              />
              Botón de ancho completo (100%)
            </label>

            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={onClose}
                className="min-h-[44px] px-4 rounded-xl bg-white/5 hover:bg-white/10 text-xs font-bold"
              >
                Cancelar
              </button>
              <button
                type="submit"
                className="min-h-[44px] px-5 rounded-xl bg-amber-honey text-[#080C0A] text-xs font-black uppercase tracking-wider inline-flex items-center gap-1.5"
              >
                <Check size={14} /> Insertar Botón
              </button>
            </div>
          </form>
        )}
      </div>
    </div>
  );
};
