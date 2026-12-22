import React, { useCallback, useEffect, useState } from 'react';
import axios from 'axios';
import {
  AlertTriangle,
  Check,
  CheckCircle,
  ChevronLeft,
  ChevronRight,
  Clock,
  ListChecks,
  Loader2,
  Mail,
  RefreshCw,
  Search,
  Send,
  X,
} from 'lucide-react';

interface QueueSummary {
  total: number;
  sent: number;
  pending: number;
  failed: number;
  progress_percent: number;
  campaign_status: string;
  is_sent: boolean;
  last_error: string;
  attempt_count: number;
}

interface QueueRecipientItem {
  id: number;
  email: string;
  name: string;
  queue_status: 'SENT' | 'PENDING' | 'FAILED';
  sent_at: string | null;
}

interface CampaignQueueModalProps {
  campaignId: number | null;
  campaignSubject: string;
  apiUrl: string;
  onClose: () => void;
  onDispatched?: () => void;
  showToast: {
    success: (msg: string) => void;
    error: (msg: string) => void;
  };
  showConfirm: (message: string, title?: string) => Promise<boolean>;
}

type StatusFilter = 'all' | 'pending' | 'sent' | 'failed';

export const CampaignQueueModal: React.FC<CampaignQueueModalProps> = ({
  campaignId,
  campaignSubject,
  apiUrl,
  onClose,
  onDispatched,
  showToast,
  showConfirm,
}) => {
  const [summary, setSummary] = useState<QueueSummary | null>(null);
  const [items, setItems] = useState<QueueRecipientItem[]>([]);
  const [statusFilter, setStatusFilter] = useState<StatusFilter>('all');
  const [search, setSearch] = useState('');
  const [debouncedSearch, setDebouncedSearch] = useState('');
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const [totalFiltered, setTotalFiltered] = useState(0);
  const [loading, setLoading] = useState(false);
  const [dispatching, setDispatching] = useState(false);
  const [selectedEmails, setSelectedEmails] = useState<string[]>([]);
  const [showPasteBox, setShowPasteBox] = useState(false);
  const [pastedEmails, setPastedEmails] = useState('');
  const [markingSent, setMarkingSent] = useState(false);
  const [unlocking, setUnlocking] = useState(false);

  useEffect(() => {
    const timer = setTimeout(() => {
      setDebouncedSearch(search.trim());
      setPage(1);
    }, 300);
    return () => clearTimeout(timer);
  }, [search]);

  const fetchQueue = useCallback(
    async (silent = false) => {
      if (!campaignId) return;
      if (!silent) setLoading(true);
      const token = localStorage.getItem('token');
      try {
        const res = await axios.get(`${apiUrl}/blog/campaigns/${campaignId}/dispatch_queue/`, {
          headers: { Authorization: `Bearer ${token}` },
          params: {
            status: statusFilter,
            search: debouncedSearch || undefined,
            page,
            page_size: 50,
          },
        });
        setSummary(res.data.summary);
        setItems(res.data.results || []);
        setTotalPages(res.data.pagination?.total_pages || 1);
        setTotalFiltered(res.data.pagination?.total_filtered || 0);
      } catch (err: any) {
        if (!silent) {
          showToast.error(err.response?.data?.error || 'No se pudo cargar la cola de envío.');
        }
      } finally {
        if (!silent) setLoading(false);
      }
    },
    [campaignId, apiUrl, statusFilter, debouncedSearch, page, showToast]
  );

  useEffect(() => {
    if (!campaignId) return;
    fetchQueue();
  }, [campaignId, fetchQueue]);

  // Auto-poll every 3s while campaign is actively PROCESSING
  useEffect(() => {
    if (!campaignId || summary?.campaign_status !== 'PROCESSING') return;
    const interval = setInterval(() => {
      fetchQueue(true);
    }, 3000);
    return () => clearInterval(interval);
  }, [campaignId, summary?.campaign_status, fetchQueue]);

  if (!campaignId) return null;

  const remainingCount = (summary?.pending || 0) + (summary?.failed || 0);
  const isProcessing = summary?.campaign_status === 'PROCESSING';

  const toggleSelectEmail = (email: string) => {
    setSelectedEmails(prev =>
      prev.includes(email) ? prev.filter(e => e !== email) : [...prev, email]
    );
  };

  const toggleSelectVisiblePending = () => {
    const visibleNotSent = items
      .filter(i => i.queue_status !== 'SENT')
      .map(i => i.email);
    const allSelected =
      visibleNotSent.length > 0 && visibleNotSent.every(em => selectedEmails.includes(em));
    if (allSelected) {
      setSelectedEmails(prev => prev.filter(em => !visibleNotSent.includes(em)));
    } else {
      setSelectedEmails(prev => Array.from(new Set([...prev, ...visibleNotSent])));
    }
  };

  const handleMarkEmailsAsSent = async (emailsToMark: string[] | string) => {
    if (!campaignId) return;
    setMarkingSent(true);
    const token = localStorage.getItem('token');
    try {
      const res = await axios.post(
        `${apiUrl}/blog/campaigns/${campaignId}/mark_sent/`,
        { emails: emailsToMark },
        { headers: { Authorization: `Bearer ${token}` } }
      );
      showToast.success(res.data?.message || 'Correos marcados como enviados.');
      setSelectedEmails([]);
      setPastedEmails('');
      setShowPasteBox(false);
      await fetchQueue();
      onDispatched?.();
    } catch (err: any) {
      showToast.error(err.response?.data?.error || 'No se pudieron marcar los correos.');
    } finally {
      setMarkingSent(false);
    }
  };

  const handleDispatch = async (onlyPending: boolean) => {
    if (!campaignId) return;
    const confirmMsg = onlyPending
      ? `Se enviará la campaña únicamente a los ${remainingCount} destinatario(s) pendientes o fallidos, omitiendo a los ${summary?.sent || 0} ya enviados.`
      : `¿Deseas reenviar la campaña a TODOS los ${summary?.total || 0} suscriptores activos (incluyendo los ya enviados)?`;
    const confirmed = await showConfirm(
      confirmMsg,
      onlyPending ? 'Continuar Cola de Envío' : 'Reenviar a Todos'
    );
    if (!confirmed) return;

    setDispatching(true);
    const token = localStorage.getItem('token');
    try {
      const res = await axios.post(
        `${apiUrl}/blog/campaigns/${campaignId}/send_campaign/`,
        { only_pending: onlyPending, resend: !onlyPending },
        { headers: { Authorization: `Bearer ${token}` } }
      );
      showToast.success(res.data?.message || 'Cola de envío iniciada.');
      await fetchQueue();
      onDispatched?.();
    } catch (err: any) {
      showToast.error(err.response?.data?.error || 'Error al iniciar el envío.');
    } finally {
      setDispatching(false);
    }
  };

  const handleReleaseLock = async () => {
    if (!campaignId) return;
    const confirmed = await showConfirm(
      '¿Desbloquear esta cola? Úsalo solo si el envío se detuvo por un reinicio del servidor y quieres reanudar o conciliar manualmente.',
      'Desbloquear Cola'
    );
    if (!confirmed) return;

    setUnlocking(true);
    const token = localStorage.getItem('token');
    try {
      const res = await axios.post(
        `${apiUrl}/blog/campaigns/${campaignId}/release_lock/`,
        {},
        { headers: { Authorization: `Bearer ${token}` } }
      );
      showToast.success(res.data?.message || 'Cola desbloqueada.');
      await fetchQueue();
      onDispatched?.();
    } catch (err: any) {
      showToast.error(err.response?.data?.error || 'No se pudo desbloquear la cola.');
    } finally {
      setUnlocking(false);
    }
  };

  return (
    <div className="fixed inset-0 z-[120] flex items-center justify-center bg-black/80 backdrop-blur-md p-4">
      <div className="w-full max-w-4xl max-h-[90vh] flex flex-col bg-[#0c0d13] border border-white/15 rounded-3xl shadow-2xl overflow-hidden text-[#F4F6F0]">
        {/* Header */}
        <div className="px-6 py-5 border-b border-white/10 flex items-center justify-between gap-4 bg-white/[0.02]">
          <div className="flex items-center gap-3 min-w-0">
            <div className="w-10 h-10 rounded-2xl bg-amber-honey/15 border border-amber-honey/30 flex items-center justify-center text-amber-honey shrink-0">
              <ListChecks size={18} />
            </div>
            <div className="min-w-0">
              <div className="flex items-center gap-2 flex-wrap">
                <h3 className="text-sm font-black uppercase tracking-wider truncate">
                  Cola de Envío — {campaignSubject}
                </h3>
                {summary?.campaign_status && (
                  <span
                    className={`px-2 py-0.5 rounded-full text-[9px] font-black uppercase tracking-widest border ${
                      summary.campaign_status === 'SENT'
                        ? 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30'
                        : summary.campaign_status === 'PROCESSING'
                        ? 'bg-amber-honey/15 text-amber-honey border-amber-honey/30 animate-pulse'
                        : summary.campaign_status === 'FAILED'
                        ? 'bg-red-500/15 text-red-300 border-red-500/30'
                        : 'bg-white/10 text-white/70 border-white/20'
                    }`}
                  >
                    {summary.campaign_status}
                  </span>
                )}
              </div>
              <p className="text-[11px] text-[#F4F6F0]/55 mt-0.5">
                Checklist en tiempo real de destinatarios enviados, pendientes y fallidos sin duplicados.
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2 shrink-0">
            <button
              type="button"
              onClick={() => fetchQueue()}
              disabled={loading}
              className="w-9 h-9 rounded-xl bg-white/5 hover:bg-white/10 border border-white/10 flex items-center justify-center text-[#F4F6F0]/70 hover:text-amber-honey transition-all"
              title="Actualizar cola"
            >
              <RefreshCw size={14} className={loading ? 'animate-spin' : ''} />
            </button>
            <button
              type="button"
              onClick={onClose}
              className="w-9 h-9 rounded-xl bg-white/5 hover:bg-red-500/15 border border-white/10 hover:border-red-500/30 flex items-center justify-center text-[#F4F6F0]/70 hover:text-red-300 transition-all"
              title="Cerrar"
            >
              <X size={16} />
            </button>
          </div>
        </div>

        {/* Summary & Progress */}
        <div className="px-6 py-4 border-b border-white/10 bg-white/[0.01] space-y-3">
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            <div className="p-3 rounded-2xl bg-white/5 border border-white/10">
              <span className="text-[9px] uppercase tracking-widest text-[#F4F6F0]/50 font-black block">
                Total en Audiencia
              </span>
              <span className="text-xl font-black font-mono text-[#F4F6F0]">
                {summary?.total ?? '—'}
              </span>
            </div>
            <div className="p-3 rounded-2xl bg-emerald-500/10 border border-emerald-500/20">
              <span className="text-[9px] uppercase tracking-widest text-emerald-300/80 font-black block">
                Ya Enviados
              </span>
              <span className="text-xl font-black font-mono text-emerald-300">
                {summary?.sent ?? '—'}
              </span>
            </div>
            <div className="p-3 rounded-2xl bg-amber-honey/10 border border-amber-honey/25">
              <span className="text-[9px] uppercase tracking-widest text-amber-honey/80 font-black block">
                Pendientes en Cola
              </span>
              <span className="text-xl font-black font-mono text-amber-honey">
                {summary?.pending ?? '—'}
              </span>
            </div>
            <div className="p-3 rounded-2xl bg-red-500/10 border border-red-500/20">
              <span className="text-[9px] uppercase tracking-widest text-red-300/80 font-black block">
                Fallidos (Reintentables)
              </span>
              <span className="text-xl font-black font-mono text-red-300">
                {summary?.failed ?? '—'}
              </span>
            </div>
          </div>

          <div className="space-y-1">
            <div className="flex items-center justify-between text-[10px] font-bold uppercase tracking-widest text-[#F4F6F0]/60">
              <span>Progreso de Despacho</span>
              <span className="font-mono text-amber-honey">{summary?.progress_percent ?? 0}%</span>
            </div>
            <div className="w-full h-2 rounded-full bg-white/10 overflow-hidden">
              <div
                className="h-full bg-gradient-to-r from-amber-honey to-emerald-400 transition-all duration-500"
                style={{ width: `${Math.min(100, summary?.progress_percent || 0)}%` }}
              />
            </div>
          </div>

          {summary?.last_error && (
            <div className="px-3 py-2 rounded-xl bg-red-500/10 border border-red-500/25 text-[11px] text-red-200 flex items-start gap-2">
              <AlertTriangle size={14} className="shrink-0 mt-0.5 text-red-400" />
              <span className="break-words">{summary.last_error}</span>
            </div>
          )}
        </div>

        {/* Filters & Reconciliation Tools */}
        <div className="px-6 py-3 border-b border-white/10 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-1.5 flex-wrap">
            {(
              [
                { id: 'all', label: 'Todos' },
                { id: 'pending', label: 'Pendientes' },
                { id: 'sent', label: 'Enviados' },
                { id: 'failed', label: 'Fallidos' },
              ] as { id: StatusFilter; label: string }[]
            ).map(tab => (
              <button
                key={tab.id}
                type="button"
                onClick={() => {
                  setStatusFilter(tab.id);
                  setPage(1);
                }}
                className={`px-3 py-1.5 rounded-xl text-[10px] font-black uppercase tracking-widest transition-all border ${
                  statusFilter === tab.id
                    ? 'bg-amber-honey text-black border-amber-honey'
                    : 'bg-white/5 text-[#F4F6F0]/70 border-white/10 hover:bg-white/10'
                }`}
              >
                {tab.label}
              </button>
            ))}
          </div>

          <div className="flex items-center gap-2 flex-1 sm:flex-initial justify-end">
            <div className="relative flex-1 sm:w-60">
              <Search size={13} className="absolute left-3 top-1/2 -translate-y-1/2 text-[#F4F6F0]/40" />
              <input
                type="text"
                value={search}
                onChange={e => setSearch(e.target.value)}
                placeholder="Buscar correo o nombre..."
                className="w-full pl-8 pr-3 py-1.5 bg-white/5 border border-white/10 rounded-xl text-xs text-[#F4F6F0] placeholder:text-[#F4F6F0]/35 focus:outline-none focus:border-amber-honey/50"
              />
            </div>

            {!isProcessing && (
              <button
                type="button"
                onClick={() => setShowPasteBox(v => !v)}
                className="px-3 py-1.5 rounded-xl bg-white/5 hover:bg-white/10 border border-white/10 text-[10px] font-black uppercase tracking-widest text-[#F4F6F0]/80 transition-all"
                title="Pegar correos que ya se enviaron anteriormente para omitirlos"
              >
                Conciliar previos
              </button>
            )}
          </div>
        </div>

        {/* Optional Bulk Mark Sent Paste Box */}
        {showPasteBox && (
          <div className="px-6 py-3 border-b border-white/10 bg-amber-honey/5 space-y-2">
            <p className="text-[11px] text-[#F4F6F0]/80">
              Si la ejecución anterior se detuvo antes de guardar registro, pega aquí los correos que{' '}
              <strong>ya recibieron el mensaje</strong> (separados por coma o salto de línea) para marcarlos como enviados antes de continuar:
            </p>
            <textarea
              rows={3}
              value={pastedEmails}
              onChange={e => setPastedEmails(e.target.value)}
              placeholder="correo1@ejemplo.com, correo2@ejemplo.com"
              className="w-full p-2.5 bg-black/40 border border-white/15 rounded-xl text-xs font-mono text-[#F4F6F0] focus:outline-none focus:border-amber-honey/50"
            />
            <div className="flex items-center justify-end gap-2">
              <button
                type="button"
                onClick={() => setShowPasteBox(false)}
                className="px-3 py-1.5 rounded-xl text-[10px] font-bold uppercase tracking-widest text-[#F4F6F0]/60 hover:text-white"
              >
                Cancelar
              </button>
              <button
                type="button"
                disabled={markingSent || !pastedEmails.trim()}
                onClick={() => handleMarkEmailsAsSent(pastedEmails)}
                className="px-4 py-1.5 rounded-xl bg-emerald-500/20 hover:bg-emerald-500/30 border border-emerald-500/40 text-emerald-200 text-[10px] font-black uppercase tracking-widest disabled:opacity-40"
              >
                {markingSent ? 'Guardando...' : 'Marcar lista como enviados'}
              </button>
            </div>
          </div>
        )}

        {/* Checklist Body */}
        <div className="flex-1 overflow-y-auto px-6 py-3 space-y-1.5">
          {items.some(i => i.queue_status !== 'SENT') && !isProcessing && (
            <div className="flex items-center justify-between pb-2 mb-1 border-b border-white/5 text-[10px] text-[#F4F6F0]/55">
              <button
                type="button"
                onClick={toggleSelectVisiblePending}
                className="hover:text-amber-honey font-bold uppercase tracking-wider"
              >
                Seleccionar / deseleccionar pendientes visibles
              </button>
              {selectedEmails.length > 0 && (
                <button
                  type="button"
                  disabled={markingSent}
                  onClick={() => handleMarkEmailsAsSent(selectedEmails)}
                  className="px-3 py-1 rounded-lg bg-emerald-500/15 hover:bg-emerald-500/25 border border-emerald-500/30 text-emerald-300 font-black uppercase tracking-wider flex items-center gap-1"
                >
                  <Check size={11} /> Marcar {selectedEmails.length} como enviado(s)
                </button>
              )}
            </div>
          )}

          {loading && items.length === 0 ? (
            <div className="py-12 flex flex-col items-center justify-center text-[#F4F6F0]/50 gap-2">
              <Loader2 size={22} className="animate-spin text-amber-honey" />
              <span className="text-xs">Cargando cola de destinatarios...</span>
            </div>
          ) : items.length === 0 ? (
            <div className="py-12 text-center text-xs text-[#F4F6F0]/50">
              No hay destinatarios que coincidan con el filtro seleccionado.
            </div>
          ) : (
            items.map(item => {
              const isSent = item.queue_status === 'SENT';
              const isFailed = item.queue_status === 'FAILED';
              const isSelected = selectedEmails.includes(item.email);
              return (
                <div
                  key={item.id}
                  className={`flex items-center justify-between gap-3 px-3.5 py-2.5 rounded-2xl border transition-all ${
                    isSent
                      ? 'bg-emerald-500/[0.04] border-emerald-500/15'
                      : isFailed
                      ? 'bg-red-500/[0.05] border-red-500/20'
                      : 'bg-white/[0.03] border-white/10'
                  }`}
                >
                  <div className="flex items-center gap-3 min-w-0">
                    {!isSent && !isProcessing ? (
                      <input
                        type="checkbox"
                        checked={isSelected}
                        onChange={() => toggleSelectEmail(item.email)}
                        className="w-4 h-4 rounded accent-amber-500 cursor-pointer shrink-0"
                      />
                    ) : (
                      <div className="w-4 h-4 flex items-center justify-center shrink-0">
                        {isSent ? (
                          <CheckCircle size={14} className="text-emerald-400" />
                        ) : (
                          <Clock size={14} className="text-amber-honey" />
                        )}
                      </div>
                    )}
                    <Mail size={13} className="text-[#F4F6F0]/40 shrink-0" />
                    <div className="min-w-0">
                      <div className="text-xs font-mono text-[#F4F6F0] truncate">{item.email}</div>
                      {item.name && (
                        <div className="text-[10px] text-[#F4F6F0]/50 truncate">{item.name}</div>
                      )}
                    </div>
                  </div>

                  <div className="flex items-center gap-2.5 shrink-0">
                    {item.sent_at && (
                      <span className="text-[10px] font-mono text-[#F4F6F0]/45 hidden sm:inline">
                        {new Date(item.sent_at).toLocaleString()}
                      </span>
                    )}
                    <span
                      className={`px-2.5 py-0.5 rounded-full text-[9px] font-black uppercase tracking-widest border ${
                        isSent
                          ? 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30'
                          : isFailed
                          ? 'bg-red-500/15 text-red-300 border-red-500/30'
                          : 'bg-amber-honey/15 text-amber-honey border-amber-honey/30'
                      }`}
                    >
                      {isSent ? 'Enviado' : isFailed ? 'Fallido' : 'En Cola'}
                    </span>
                  </div>
                </div>
              );
            })
          )}
        </div>

        {/* Footer: Pagination & Dispatch Controls */}
        <div className="px-6 py-4 border-t border-white/10 bg-white/[0.02] flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2 text-[11px] text-[#F4F6F0]/60">
            <span>
              Página {page} de {totalPages} ({totalFiltered} registros)
            </span>
            <button
              type="button"
              disabled={page <= 1}
              onClick={() => setPage(p => Math.max(1, p - 1))}
              className="w-7 h-7 rounded-lg bg-white/5 border border-white/10 flex items-center justify-center disabled:opacity-30 hover:bg-white/10"
            >
              <ChevronLeft size={13} />
            </button>
            <button
              type="button"
              disabled={page >= totalPages}
              onClick={() => setPage(p => Math.min(totalPages, p + 1))}
              className="w-7 h-7 rounded-lg bg-white/5 border border-white/10 flex items-center justify-center disabled:opacity-30 hover:bg-white/10"
            >
              <ChevronRight size={13} />
            </button>
          </div>

          <div className="flex items-center gap-2 flex-wrap">
            {isProcessing && (
              <button
                type="button"
                disabled={unlocking}
                onClick={handleReleaseLock}
                className="px-4 py-2 rounded-xl bg-red-500/15 hover:bg-red-500/25 border border-red-500/35 text-[10px] font-black uppercase tracking-widest text-red-200 disabled:opacity-40 transition-all"
                title="Liberar bloqueo si el envío se interrumpió tras un reinicio"
              >
                {unlocking ? 'Desbloqueando...' : 'Desbloquear Cola'}
              </button>
            )}
            {summary && summary.sent > 0 && (
              <button
                type="button"
                disabled={dispatching || isProcessing}
                onClick={() => handleDispatch(false)}
                className="px-4 py-2 rounded-xl bg-white/5 hover:bg-white/10 border border-white/15 text-[10px] font-black uppercase tracking-widest text-[#F4F6F0]/80 disabled:opacity-40 transition-all"
              >
                Reenviar a Todos
              </button>
            )}
            <button
              type="button"
              disabled={dispatching || isProcessing || remainingCount === 0}
              onClick={() => handleDispatch(true)}
              className="px-5 py-2 rounded-xl bg-amber-honey hover:bg-amber-gold text-black text-[10px] font-black uppercase tracking-widest flex items-center gap-1.5 shadow-lg shadow-amber-honey/15 disabled:opacity-40 transition-all"
            >
              {isProcessing ? (
                <>
                  <Loader2 size={13} className="animate-spin" /> Procesando Cola...
                </>
              ) : (
                <>
                  <Send size={13} /> Continuar Cola ({remainingCount})
                </>
              )}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};
