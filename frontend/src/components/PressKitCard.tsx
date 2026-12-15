import React, { useState } from 'react';
import { Check, Copy, Download, ExternalLink, FileText, Eye, X } from 'lucide-react';
import { AnimatePresence, motion } from 'framer-motion';
import { showToast } from '../lib/notifications';

const PRESS_KIT_FILENAME = 'Presskit Ambar.pdf';
const PRESS_KIT_PATH = encodeURI(`/PressKit/${PRESS_KIT_FILENAME}`);
const PRESS_KIT_SIZE_LABEL = '64.9 MB';

export const PressKitCard: React.FC = () => {
  const [copied, setCopied] = useState(false);
  const [isPreviewOpen, setIsPreviewOpen] = useState(false);

  const handleCopyLink = async () => {
    const absoluteUrl =
      typeof window !== 'undefined'
        ? `${window.location.origin}${PRESS_KIT_PATH}`
        : PRESS_KIT_PATH;

    try {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        await navigator.clipboard.writeText(absoluteUrl);
      } else {
        const tempInput = document.createElement('input');
        tempInput.value = absoluteUrl;
        document.body.appendChild(tempInput);
        tempInput.select();
        document.execCommand('copy');
        document.body.removeChild(tempInput);
      }
      setCopied(true);
      showToast.success('Enlace del Press Kit copiado al portapapeles.');
      setTimeout(() => setCopied(false), 2500);
    } catch (err) {
      console.error('Error al copiar enlace del Press Kit:', err);
      showToast.error('No se pudo copiar el enlace. Intenta manualmente.');
    }
  };

  return (
    <>
      <div
        style={{
          backgroundColor: 'var(--sec-contact_section-card-bg, var(--card-bg, rgba(255,255,255,0.05)))',
          borderColor: 'var(--sec-contact_section-border, var(--border-color, rgba(255,255,255,0.1)))',
        }}
        className="border p-6 rounded-3xl w-full max-w-lg transition-all backdrop-blur-md space-y-5"
      >
        <div className="flex items-start gap-4">
          <div
            style={{
              backgroundColor: 'rgba(229, 169, 59, 0.12)',
              color: 'var(--sec-contact_section-accent, var(--accent-color, #E5A93B))',
            }}
            className="w-14 h-14 rounded-2xl flex items-center justify-center shrink-0 border border-amber-honey/20"
          >
            <FileText size={24} />
          </div>

          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-2 mb-1">
              <span
                style={{ color: 'var(--sec-contact_section-accent, var(--accent-color, #E5A93B))' }}
                className="text-[9px] font-black uppercase tracking-widest"
              >
                Dossier de Prensa
              </span>
              <span className="px-2 py-0.5 rounded-full bg-white/10 border border-white/10 text-[9px] font-black uppercase tracking-wider text-[#F4F6F0]/80">
                PDF · {PRESS_KIT_SIZE_LABEL}
              </span>
            </div>
            <h3
              style={{ color: 'var(--sec-contact_section-heading, var(--heading-color, #ffffff))' }}
              className="text-base font-black tracking-tight truncate"
            >
              Press Kit Oficial — Ms Ambar
            </h3>
            <p
              style={{ color: 'var(--sec-contact_section-text, var(--text-color, #F4F6F0))' }}
              className="text-xs opacity-65 mt-0.5 leading-relaxed"
            >
              Biografía artística, trayectoria, hitos editoriales, fotografía de prensa y requerimientos técnicos.
            </p>
          </div>
        </div>

        <div className="flex flex-wrap gap-2.5 pt-1">
          <a
            href={PRESS_KIT_PATH}
            download={PRESS_KIT_FILENAME}
            style={{
              backgroundColor: 'var(--sec-contact_section-button-bg, var(--button-bg, #E5A93B))',
              color: 'var(--sec-contact_section-button-text, var(--button-text, #080c0a))',
            }}
            className="inline-flex items-center justify-center gap-2 min-h-[44px] px-5 py-2.5 rounded-2xl text-[11px] font-black uppercase tracking-wider shadow-lg hover:brightness-110 transition-all flex-1 sm:flex-none"
          >
            <Download size={15} />
            Descargar Press Kit (PDF)
          </a>

          <button
            type="button"
            onClick={() => setIsPreviewOpen(true)}
            className="inline-flex items-center justify-center gap-2 min-h-[44px] px-4 py-2.5 rounded-2xl bg-white/5 hover:bg-white/10 border border-white/15 text-[11px] font-black uppercase tracking-wider text-[#F4F6F0] transition-all"
          >
            <Eye size={15} />
            Ver en Línea
          </button>

          <button
            type="button"
            onClick={handleCopyLink}
            aria-label="Copiar enlace directo del Press Kit"
            className="inline-flex items-center justify-center gap-2 min-h-[44px] px-4 py-2.5 rounded-2xl bg-white/5 hover:bg-white/10 border border-white/15 text-[11px] font-black uppercase tracking-wider text-[#F4F6F0]/85 transition-all"
          >
            {copied ? <Check size={15} className="text-emerald-400" /> : <Copy size={15} />}
            {copied ? 'Copiado' : 'Copiar Enlace'}
          </button>
        </div>
      </div>

      {/* Executive PDF Preview Modal */}
      <AnimatePresence>
        {isPreviewOpen && (
          <div
            onClick={() => setIsPreviewOpen(false)}
            className="fixed inset-0 z-[200] bg-black/80 backdrop-blur-md flex items-center justify-center p-4 sm:p-6"
          >
            <motion.div
              onClick={(e) => e.stopPropagation()}
              initial={{ opacity: 0, scale: 0.96 }}
              animate={{ opacity: 1, scale: 1 }}
              exit={{ opacity: 0, scale: 0.96 }}
              className="w-full max-w-5xl h-[85vh] bg-[#0D100E] border border-white/15 rounded-3xl overflow-hidden flex flex-col shadow-2xl"
            >
              <div className="flex flex-wrap items-center justify-between gap-3 px-5 py-4 border-b border-white/10 bg-white/[0.03]">
                <div className="flex items-center gap-3 min-w-0">
                  <FileText size={18} className="text-amber-honey shrink-0" />
                  <div className="min-w-0">
                    <p className="text-xs font-black uppercase tracking-wider text-[#F4F6F0] truncate">
                      Press Kit Oficial — Ms Ambar
                    </p>
                    <p className="text-[10px] text-[#F4F6F0]/50">
                      {PRESS_KIT_FILENAME} · {PRESS_KIT_SIZE_LABEL}
                    </p>
                  </div>
                </div>

                <div className="flex items-center gap-2">
                  <a
                    href={PRESS_KIT_PATH}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex items-center gap-1.5 min-h-[40px] px-3.5 py-2 rounded-xl bg-white/5 hover:bg-white/10 border border-white/10 text-[10px] font-black uppercase tracking-wider text-[#F4F6F0]"
                  >
                    <ExternalLink size={13} />
                    Abrir pestaña
                  </a>
                  <a
                    href={PRESS_KIT_PATH}
                    download={PRESS_KIT_FILENAME}
                    className="inline-flex items-center gap-1.5 min-h-[40px] px-3.5 py-2 rounded-xl bg-amber-honey text-[#080C0A] text-[10px] font-black uppercase tracking-wider"
                  >
                    <Download size={13} />
                    Descargar
                  </a>
                  <button
                    type="button"
                    onClick={() => setIsPreviewOpen(false)}
                    aria-label="Cerrar vista previa del Press Kit"
                    className="w-10 h-10 rounded-xl bg-white/5 hover:bg-white/10 border border-white/10 flex items-center justify-center text-[#F4F6F0]/70 hover:text-[#F4F6F0]"
                  >
                    <X size={16} />
                  </button>
                </div>
              </div>

              <div className="flex-1 bg-black/50 relative">
                <iframe
                  src={PRESS_KIT_PATH}
                  title="Press Kit Oficial — Ms Ambar"
                  className="w-full h-full border-0"
                />
              </div>
            </motion.div>
          </div>
        )}
      </AnimatePresence>
    </>
  );
};
