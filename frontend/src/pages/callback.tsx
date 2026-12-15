import React, { useEffect, useState } from 'react';
import Head from 'next/head';
import { useRouter } from 'next/router';
import Link from 'next/link';
import { CheckCircle2, AlertTriangle, Loader2, Music, ExternalLink } from 'lucide-react';
import api from '../lib/api';

const SpotifyCallbackPage: React.FC = () => {
  const router = useRouter();
  const [status, setStatus] = useState<'loading' | 'idle' | 'success' | 'error'>('loading');
  const [message, setMessage] = useState('Validando autorización de Spotify...');
  const [connecting, setConnecting] = useState(false);

  useEffect(() => {
    if (!router.isReady) return;

    const { code, state, error } = router.query;
    if (error) {
      setStatus('error');
      setMessage(`Spotify rechazó la autorización: ${String(error)}`);
      return;
    }

    if (!code || !state) {
      setStatus('idle');
      setMessage('Esta ruta procesa automáticamente el retorno de Spotify OAuth. Puedes iniciar la vinculación aquí.');
      return;
    }

    const token = typeof window !== 'undefined' ? localStorage.getItem('token') : null;
    if (!token) {
      setStatus('error');
      setMessage('Debes iniciar sesión como administrador para vincular Spotify.');
      return;
    }

    let cancelled = false;
    api
      .post('/music/spotify/callback/', {
        code: String(code),
        state: String(state),
      })
      .then((res) => {
        if (cancelled) return;
        setStatus('success');
        setMessage(
          res.data?.connected
            ? 'Cuenta de Spotify vinculada correctamente. Redirigiendo al panel...'
            : 'Autorización procesada.'
        );
        setTimeout(() => {
          router.replace('/dashboard');
        }, 1800);
      })
      .catch((err) => {
        if (cancelled) return;
        setStatus('error');
        setMessage(
          err.response?.data?.error ||
            'No se pudo completar el intercambio OAuth con Spotify.'
        );
      });

    return () => {
      cancelled = true;
    };
  }, [router.isReady, router.query, router]);

  const handleStartSpotifyOAuth = async () => {
    setConnecting(true);
    try {
      const res = await api.get('/music/spotify/auth-url/');
      if (res.data?.url) {
        window.location.href = res.data.url;
        return;
      }
      setStatus('error');
      setMessage('No se recibió la URL de autorización de Spotify.');
    } catch (err: any) {
      setStatus('error');
      setMessage(
        err.response?.data?.error ||
          'Inicia sesión como administrador para autorizar Spotify.'
      );
    } finally {
      setConnecting(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#080C0A] text-[#F4F6F0] flex items-center justify-center p-6">
      <Head>
        <title>Ms Ambar | Conectando Spotify</title>
      </Head>

      <div className="w-full max-w-md rounded-3xl border border-white/10 bg-white/[0.03] backdrop-blur-xl p-8 text-center space-y-5 shadow-2xl">
        <div className="w-14 h-14 mx-auto rounded-2xl bg-amber-honey/10 border border-amber-honey/30 flex items-center justify-center text-amber-honey">
          {status === 'loading' ? (
            <Loader2 size={26} className="animate-spin" />
          ) : status === 'success' ? (
            <CheckCircle2 size={26} className="text-emerald-400" />
          ) : status === 'idle' ? (
            <Music size={26} className="text-[#1DB954]" />
          ) : (
            <AlertTriangle size={26} className="text-red-400" />
          )}
        </div>

        <div className="space-y-1.5">
          <p className="text-[10px] font-black uppercase tracking-[0.25em] text-amber-honey">
            Spotify OAuth
          </p>
          <h1 className="text-xl font-black tracking-tight">
            {status === 'loading'
              ? 'Conectando con Spotify'
              : status === 'success'
                ? 'Conexión Exitosa'
                : status === 'idle'
                  ? 'Vincular Cuenta de Spotify'
                  : 'Error de Vinculación'}
          </h1>
          <p className="text-xs text-[#F4F6F0]/70 leading-relaxed">{message}</p>
        </div>

        <div className="flex flex-wrap items-center justify-center gap-3 pt-2">
          {status === 'idle' && (
            <button
              type="button"
              onClick={handleStartSpotifyOAuth}
              disabled={connecting}
              className="inline-flex items-center gap-2 min-h-[44px] px-5 py-2.5 rounded-xl bg-[#1DB954] hover:brightness-110 text-black text-xs font-black uppercase tracking-wider disabled:opacity-50"
            >
              {connecting ? <Loader2 size={14} className="animate-spin" /> : <ExternalLink size={14} />}
              Autorizar en Spotify
            </button>
          )}
          <Link
            href="/musica"
            className="inline-flex items-center gap-2 min-h-[44px] px-5 py-2.5 rounded-xl bg-white/5 hover:bg-white/10 border border-white/10 text-xs font-black uppercase tracking-wider"
          >
            <Music size={14} />
            Ir a Música
          </Link>
          <Link
            href="/dashboard"
            className="inline-flex items-center gap-2 min-h-[44px] px-5 py-2.5 rounded-xl bg-amber-honey text-[#080C0A] text-xs font-black uppercase tracking-wider"
          >
            Panel Admin
          </Link>
        </div>
      </div>
    </div>
  );
};

export default SpotifyCallbackPage;
