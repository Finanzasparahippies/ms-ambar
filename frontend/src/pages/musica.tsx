import React, { useEffect, useState, useRef, useCallback } from 'react';
import Head from 'next/head';
import { motion, AnimatePresence } from 'framer-motion';
import { Play, Pause, Share2, Disc, Youtube, Music, RefreshCw, Volume2, Sparkles, Send, SkipBack, SkipForward, ExternalLink, Headphones } from 'lucide-react';
import axios from 'axios';
import api from '../lib/api';
import ThemedSection from '../components/ThemedSection';
import { getApiUrl } from '../lib/utils';
import { showToast } from '../lib/notifications';

interface TrackItem {
  id: number;
  track_number: number;
  title: string;
  duration_seconds: number;
  duration_display: string;
  full_audio_url?: string;
  audio_file?: string;
  preview_url?: string;
  spotify_id?: string;
  youtube_id?: string;
  itunes_id?: string;
  is_single?: boolean;
  cover_url?: string;
  image_url?: string;
  album_title?: string;
}

interface AlbumItem {
  id: number;
  title: string;
  release_year: string;
  cover_url: string;
  description: string;
  spotify_url?: string;
  apple_music_url?: string;
  youtube_url?: string;
  youtube_music_url?: string;
  amazon_music_url?: string;
  spotify_id?: string;
  youtube_id?: string;
  itunes_id?: string;
  tracks: TrackItem[];
}

export interface PlaylistItem {
  id: number;
  title: string;
  platform: 'spotify' | 'youtube' | 'apple_music' | 'amazon_music';
  render_type: 'iframe' | 'api_sync';
  embed_url: string;
  external_id?: string;
  description?: string;
  is_active: boolean;
  order: number;
}

class IframeErrorBoundary extends React.Component<
  { children: React.ReactNode; title: string },
  { hasError: boolean }
> {
  constructor(props: { children: React.ReactNode; title: string }) {
    super(props);
    this.state = { hasError: false };
  }

  static getDerivedStateFromError() {
    return { hasError: true };
  }

  componentDidCatch(error: any, errorInfo: any) {
    console.warn('[IframeErrorBoundary] Error al renderizar reproductor embebido:', error, errorInfo);
  }

  render() {
    if (this.state.hasError) {
      return (
        <div className="amber-glass border border-amber-honey/20 p-8 rounded-[2.5rem] text-center max-w-lg mx-auto flex flex-col items-center justify-center my-6 shadow-xl">
          <div className="w-12 h-12 rounded-full bg-amber-honey/10 border border-amber-honey/30 flex items-center justify-center mb-3 text-amber-honey">
            <Disc size={24} className="animate-spin" />
          </div>
          <h4 className="text-sm font-black uppercase text-white tracking-tight mb-1">
            Reproductor no disponible
          </h4>
          <p className="text-[11px] font-mono opacity-60 text-amber-honey/80">
            No se pudo cargar el reproductor para "{this.props.title}". Verifica el enlace o intenta más tarde.
          </p>
        </div>
      );
    }
    return this.props.children;
  }
}

const DEFAULT_COVER = 'https://images.unsplash.com/photo-1614613535308-eb5fbd3d2c17?w=800&q=80';

const OFFICIAL_LINKS = {
  youtube: 'https://www.youtube.com/c/ambarcarvajal',
  spotify: 'https://open.spotify.com/artist/0jgJv4J29BJiJu1luw2SdA',
  appleMusic: 'https://music.apple.com/us/artist/ms-ambar/1565253542',
  youtubeMusic: 'https://music.youtube.com/@Ms.AmbarOficial',
  amazonMusic: 'https://music.amazon.com/artists/B09S6TLQ5B/ms-ambar'
};

const AlbumCoverImage: React.FC<{ src?: string; alt: string }> = ({ src, alt }) => {
  const [imgSrc, setImgSrc] = useState<string>(src || DEFAULT_COVER);

  useEffect(() => {
    setImgSrc(src || DEFAULT_COVER);
  }, [src]);

  return (
    <img
      src={imgSrc}
      alt={alt}
      loading="lazy"
      onError={() => setImgSrc(DEFAULT_COVER)}
      className="w-full h-full object-cover transition-all duration-700 group-hover:scale-105"
    />
  );
};

const MusicPage: React.FC = () => {
  const [albums, setAlbums] = useState<AlbumItem[]>([]);
  const [playlists, setPlaylists] = useState<PlaylistItem[]>([]);
  const [discographyDescription, setDiscographyDescription] = useState<string>(
    'Explora las resonancias místicas, producciones acústicas y sencillos oficiales de Ms. Ambar en todas las plataformas digitales ✨🎶'
  );
  const [loading, setLoading] = useState<boolean>(true);
  const [syncing, setSyncing] = useState<boolean>(false);
  const [isAdmin, setIsAdmin] = useState<boolean>(false);
  const [activeTrack, setActiveTrack] = useState<TrackItem | null>(null);
  const [selectedAlbumId, setSelectedAlbumId] = useState<number | null>(null);
  const [isPlaying, setIsPlaying] = useState<boolean>(false);
  const audioRef = useRef<HTMLAudioElement | null>(null);

  useEffect(() => {
    checkAdminStatus();
    fetchAlbums();
    fetchMusicConfig();
    fetchPlaylists();
    return () => {
      if (audioRef.current) {
        audioRef.current.pause();
        audioRef.current = null;
      }
    };
  }, []);

  const checkAdminStatus = () => {
    if (typeof window === 'undefined') return;
    const token = localStorage.getItem('token');
    if (token) {
      try {
        const base64 = token.split('.')[1].replace(/-/g, '+').replace(/_/g, '/');
        const payload = JSON.parse(atob(base64));
        if (payload && payload.is_staff && !(payload.exp && Date.now() / 1000 > payload.exp)) {
          setIsAdmin(true);
          return;
        }
      } catch (e) { }
    }
    const userStr = localStorage.getItem('user');
    if (userStr) {
      try {
        const u = JSON.parse(userStr);
        if (u && (u.is_staff || u.is_superuser)) {
          setIsAdmin(true);
        }
      } catch (e) { }
    }
  };


  const fetchPlaylists = async () => {
    try {
      const apiUrl = getApiUrl();
      const res = await axios.get(`${apiUrl}/music/playlists/`);
      if (res.data && Array.isArray(res.data)) {
        setPlaylists(res.data);
      }
    } catch (err) {
      console.warn('[MusicPage] Usando listas por defecto:', err);
    }
  };


  const fetchMusicConfig = async () => {
    try {
      const apiUrl = getApiUrl();
      const res = await axios.get(`${apiUrl}/music/config/`);
      if (res.data && res.data.discography_description) {
        setDiscographyDescription(res.data.discography_description);
      }
    } catch (err) {
      console.warn('[MusicPage] Usando descripción por defecto:', err);
    }
  };

  const fetchAlbums = async () => {
    try {
      setLoading(true);
      const apiUrl = getApiUrl();
      const res = await axios.get(`${apiUrl}/music/albums/`);
      if (res.data && Array.isArray(res.data) && res.data.length > 0) {
        const normalized = res.data.map((item: AlbumItem) => ({
          ...item,
          title: item.title?.includes('Sinfonías') ? 'Ms Ambar Aleatorio' : item.title
        }));
        setAlbums(normalized);
      } else {
        setAlbums([]);
      }
    } catch (err) {
      console.warn('[MusicPage] Error al obtener lanzamientos:', err);
      setAlbums([]);
    } finally {
      setLoading(false);
    }
  };

  const handleSyncPlatform = async () => {
    try {
      setSyncing(true);
      const res = await api.post('/music/sync/', { query: 'Ms Ambar' });
      if (res.data) {
        showToast.success('Metadatos de plataformas sincronizados correctamente.');
        await fetchAlbums();
      }
    } catch (err: any) {
      console.error('[MusicPage] Error sincronizando plataformas:', err);
      showToast.error(
        err.response?.data?.error || 'No se pudo sincronizar el catálogo musical.'
      );
    } finally {
      setSyncing(false);
    }
  };

  const handleSharePage = async (title?: string) => {
    const shareUrl = typeof window !== 'undefined' ? window.location.href : 'https://msambar.com/musica';
    const shareTitle = title ? `Ms Ambar - ${title}` : 'Ms Ambar | Discografía & Música Oficial';
    const shareText = discographyDescription || 'Escucha la música oficial de Ms Ambar ✨🎶';

    if (typeof navigator !== 'undefined' && navigator.share) {
      try {
        await navigator.share({
          title: shareTitle,
          text: shareText,
          url: shareUrl
        });
        showToast.success('¡Gracias por compartir la música! 🎵');
        return;
      } catch (err) {
        if ((err as Error).name !== 'AbortError') {
          await copyToClipboard(shareUrl);
        }
        return;
      }
    }
    await copyToClipboard(shareUrl);
  };

  const copyToClipboard = async (text: string) => {
    try {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        await navigator.clipboard.writeText(text);
        showToast.success('¡Enlace copiado al portapapeles! 🎵');
      }
    } catch (err) {
      showToast.error('No se pudo copiar el enlace.');
    }
  };

  const toggleTrackPlayback = useCallback((track: TrackItem, albumTitle?: string, coverUrl?: string) => {
    const audioUrl = track.full_audio_url || track.audio_file || track.preview_url;
    if (!audioUrl) {
      showToast.error('Vista previa no disponible para este tema.');
      return;
    }

    const trackToPlay: TrackItem = {
      ...track,
      album_title: track.album_title || albumTitle || 'Álbum Oficial',
      cover_url: track.cover_url || track.image_url || coverUrl || DEFAULT_COVER
    };

    if (activeTrack?.id === track.id) {
      if (isPlaying && audioRef.current) {
        audioRef.current.pause();
        setIsPlaying(false);
      } else if (audioRef.current) {
        audioRef.current.play().catch((err) => {
          console.warn('Error al reanudar reproducción:', err);
          setIsPlaying(false);
          showToast.error('No se pudo reanudar la reproducción de audio.');
        });
        setIsPlaying(true);
      }
      return;
    }

    if (audioRef.current) {
      audioRef.current.pause();
    }

    const newAudio = new Audio(audioUrl);
    audioRef.current = newAudio;
    setActiveTrack(trackToPlay);
    setIsPlaying(true);

    newAudio.onended = () => {
      setIsPlaying(false);
    };

    newAudio.onerror = () => {
      setIsPlaying(false);
      showToast.error('No se pudo cargar la vista previa de audio.');
    };

    newAudio.play().catch((err) => {
      console.warn('Playback error:', err);
      setIsPlaying(false);
      showToast.error('El navegador bloqueó o falló al reproducir el audio.');
    });
  }, [activeTrack, isPlaying]);

  const FAKE_TITLES = ['Ambar Vision', 'Desierto de Cristal', 'Sinfonías de Ámbar', 'Placeholder Vacío'];

  // Filter valid albums that contain real tracks to hide secondary placeholders
  const activeAlbums = albums.filter((alb) => {
    if (!alb.tracks || alb.tracks.length === 0) return false;
    if (FAKE_TITLES.includes(alb.title)) return false;
    const hasOnlyFakeTracks = alb.tracks.every((trk) => {
      const url = trk.full_audio_url || trk.audio_file || trk.preview_url;
      return url?.includes('soundhelix.com');
    });
    if (hasOnlyFakeTracks) return false;
    return true;
  });

  return (
    <ThemedSection sectionKey="musica" className="selection:bg-amber-honey/30 min-h-screen relative overflow-hidden">
      <Head>
        <title>Ms Ambar | Discografía & Música Oficial</title>
        <meta name="description" content="Explora la música y discografía oficial de Ms Ambar. Escucha lanzamientos en Spotify, Apple Music, YouTube Music y Amazon Music." />
      </Head>

      <div className="max-w-[1400px] mx-auto px-6 md:px-10 pb-28 pt-10 relative z-10">
        <header className="mb-12 md:mb-16 flex flex-col md:flex-row md:items-end justify-between gap-8">
          <div>
            <motion.div
              initial={{ opacity: 0, y: -20 }}
              animate={{ opacity: 1, y: 0 }}
              className="flex items-center gap-3 text-amber-honey text-xs font-black uppercase tracking-[0.4em] mb-4"
            >
              <Sparkles size={16} /> Arte & Sonido Místico
            </motion.div>
            <motion.h1
              initial={{ opacity: 0, x: -50 }}
              animate={{ opacity: 1, x: 0 }}
              style={{ color: 'var(--sec-musica-heading, var(--heading-color, #ffffff))' }}
              className="text-5xl sm:text-7xl md:text-[8vw] font-black tracking-tighter leading-[0.85] mb-6"
            >
              DISCO<span style={{ color: 'var(--sec-musica-accent, var(--accent-color, #E5A93B))' }} className="text-glow">GRAFÍA</span>
            </motion.h1>

            {/* Configurable Discography Description with Emojis */}
            <motion.p
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              style={{
                color: 'var(--sec-musica-text, var(--text-color, #F4F6F0))',
                backgroundColor: 'var(--sec-musica-card-bg, var(--card-bg, rgba(12,15,13,0.6)))',
                borderColor: 'var(--sec-musica-border, var(--border-color, rgba(229,169,59,0.2)))'
              }}
              className="text-base sm:text-lg md:text-xl font-medium leading-relaxed max-w-3xl mb-4 p-5 rounded-2xl border backdrop-blur-md shadow-lg"
            >
              {discographyDescription}
            </motion.p>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <button
              onClick={() => handleSharePage()}
              style={{
                backgroundColor: 'var(--sec-musica-card-bg, rgba(255,255,255,0.05))',
                borderColor: 'var(--sec-musica-border, rgba(229,169,59,0.3))',
                color: 'var(--sec-musica-text, #ffffff)'
              }}
              className="border px-5 py-3 rounded-full text-[10px] font-black uppercase tracking-[0.2em] flex items-center gap-2 transition-all hover:scale-105 focus:outline-none focus:ring-2 focus:ring-amber-honey/50"
              title="Compartir Discografía"
            >
              <Share2 size={14} style={{ color: 'var(--sec-musica-accent, #E5A93B)' }} /> Compartir
            </button>

            {isAdmin && (
              <>
                <button
                  onClick={handleSyncPlatform}
                  disabled={syncing}
                  style={{
                    backgroundColor: 'var(--sec-musica-card-bg, rgba(255,255,255,0.05))',
                    borderColor: 'var(--sec-musica-border, rgba(229,169,59,0.3))',
                    color: 'var(--sec-musica-text, #ffffff)'
                  }}
                  className="border px-5 py-3 rounded-full text-[10px] font-black uppercase tracking-[0.2em] flex items-center gap-2 transition-all hover:scale-105 focus:outline-none focus:ring-2 focus:ring-amber-honey/50 disabled:opacity-50"
                >
                  <RefreshCw size={14} className={syncing ? 'animate-spin' : ''} style={{ color: 'var(--sec-musica-accent, #E5A93B)' }} />
                  {syncing ? 'Sincronizando APIs...' : 'Sincronizar Plataformas'}
                </button>
                <a
                  href="/callback"
                  className="border border-[#1DB954]/40 bg-[#1DB954]/10 hover:bg-[#1DB954]/20 text-[#1DB954] px-5 py-3 rounded-full text-[10px] font-black uppercase tracking-[0.2em] flex items-center gap-2 transition-all hover:scale-105"
                >
                  <ExternalLink size={14} /> Conectar Spotify
                </a>
              </>
            )}
          </div>
        </header>

        {/* Global External Streaming Platform Selector Row with Official Links */}
        <div className="flex flex-wrap gap-3 sm:gap-4 mb-16">
          <a
            href={OFFICIAL_LINKS.spotify}
            target="_blank"
            rel="noopener noreferrer"
            style={{
              backgroundColor: 'var(--sec-musica-button-bg, var(--button-bg, #E5A93B))',
              color: 'var(--sec-musica-button-text, var(--button-text, #080c0a))',
              borderColor: 'var(--sec-musica-border, #E5A93B)'
            }}
            className="border px-6 py-3.5 rounded-full text-[10px] font-black uppercase tracking-[0.25em] flex items-center gap-2.5 transition-all hover:scale-105 focus:outline-none focus:ring-2 focus:ring-amber-honey/50 shadow-lg"
          >
            <Play size={14} fill="currentColor" /> Spotify
          </a>
          <a
            href={OFFICIAL_LINKS.appleMusic}
            target="_blank"
            rel="noopener noreferrer"
            className="amber-glass border border-white/15 px-6 py-3.5 rounded-full text-[10px] font-black uppercase tracking-[0.25em] flex items-center gap-2.5 hover:bg-white/10 hover:border-amber-honey/50 transition-all hover:scale-105 focus:outline-none focus:ring-2 focus:ring-amber-honey/50 text-white"
          >
            <Disc size={14} /> Apple Music
          </a>
          <a
            href={OFFICIAL_LINKS.youtube}
            target="_blank"
            rel="noopener noreferrer"
            className="amber-glass border border-white/15 px-6 py-3.5 rounded-full text-[10px] font-black uppercase tracking-[0.25em] flex items-center gap-2.5 hover:bg-white/10 hover:border-amber-honey/50 transition-all hover:scale-105 focus:outline-none focus:ring-2 focus:ring-amber-honey/50 text-white"
          >
            <Youtube size={14} className="text-red-500" /> YouTube
          </a>
          <a
            href={OFFICIAL_LINKS.youtubeMusic}
            target="_blank"
            rel="noopener noreferrer"
            className="amber-glass border border-white/15 px-6 py-3.5 rounded-full text-[10px] font-black uppercase tracking-[0.25em] flex items-center gap-2.5 hover:bg-white/10 hover:border-amber-honey/50 transition-all hover:scale-105 focus:outline-none focus:ring-2 focus:ring-amber-honey/50 text-white"
          >
            <Youtube size={14} className="text-red-500" /> YouTube Music
          </a>
          <a
            href={OFFICIAL_LINKS.amazonMusic}
            target="_blank"
            rel="noopener noreferrer"
            className="amber-glass border border-white/15 px-6 py-3.5 rounded-full text-[10px] font-black uppercase tracking-[0.25em] flex items-center gap-2.5 hover:bg-white/10 hover:border-amber-honey/50 transition-all hover:scale-105 focus:outline-none focus:ring-2 focus:ring-amber-honey/50 text-white"
          >
            <Music size={14} className="text-cyan-400" /> Amazon Music
          </a>
        </div>

        {/* Albums Section or Empty State */}
        {!loading && activeAlbums.length === 0 ? (
          <motion.div
            initial={{ opacity: 0, scale: 0.95 }}
            animate={{ opacity: 1, scale: 1 }}
            className="amber-glass border border-amber-honey/20 p-12 md:p-20 rounded-[3rem] text-center max-w-2xl mx-auto flex flex-col items-center justify-center my-16 shadow-2xl"
          >
            <div className="w-20 h-20 rounded-full bg-amber-honey/10 border border-amber-honey/30 flex items-center justify-center mb-6 text-amber-honey">
              <Disc size={40} className="animate-pulse" />
            </div>
            <h3 className="text-2xl md:text-3xl font-black uppercase tracking-tight mb-3 text-white">
              Esperando información nueva
            </h3>
            <p className="opacity-60 text-sm max-w-md mb-8 leading-relaxed">
              No hay lanzamientos cargados en este momento.
            </p>
            {isAdmin && (
              <button
                onClick={handleSyncPlatform}
                disabled={syncing}
                className="bg-amber-honey text-black hover:bg-amber-gold border border-amber-honey px-8 py-4 rounded-full text-xs font-black uppercase tracking-[0.2em] flex items-center gap-2.5 transition-all hover:scale-105 focus:outline-none focus:ring-2 focus:ring-amber-honey/50 shadow-xl shadow-amber-honey/20 disabled:opacity-50"
              >
                <RefreshCw size={16} className={syncing ? 'animate-spin' : ''} />
                {syncing ? 'Sincronizando Plataformas...' : 'Sincronizar Ahora'}
              </button>
            )}
          </motion.div>

        ) : (
          <div className="space-y-12">
            {/* Discography Shelf Selector when multiple releases exist */}
            {activeAlbums.length > 1 && (
              <div className="space-y-4">
                <div className="flex items-center justify-between">
                  <span className="text-[10px] font-black uppercase tracking-[0.35em] text-amber-honey/80 flex items-center gap-2">
                    <Headphones size={13} /> Catálogo Oficial ({activeAlbums.length} Lanzamientos)
                  </span>
                </div>
                <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 gap-4">
                  {activeAlbums.map((alb, idx) => {
                    const isSelected = (selectedAlbumId ?? activeAlbums[0]?.id) === alb.id;
                    return (
                      <button
                        key={alb.id}
                        type="button"
                        onClick={() => setSelectedAlbumId(alb.id)}
                        className={`group text-left p-3 rounded-3xl border transition-all ${
                          isSelected
                            ? 'bg-amber-honey/15 border-amber-honey shadow-lg shadow-amber-honey/10 scale-[1.02]'
                            : 'bg-white/[0.03] border-white/10 hover:bg-white/[0.07] hover:border-white/25'
                        }`}
                      >
                        <div className="aspect-square rounded-2xl overflow-hidden mb-3 relative border border-white/10">
                          <AlbumCoverImage src={alb.cover_url} alt={alb.title} />
                          {idx === 0 && (
                            <span className="absolute top-2 left-2 px-2 py-0.5 rounded-full bg-amber-honey text-black text-[8px] font-black uppercase tracking-wider">
                              Nuevo
                            </span>
                          )}
                        </div>
                        <p className="text-xs font-black text-white truncate">{alb.title}</p>
                        <p className="text-[10px] font-mono text-amber-honey/75">
                          {alb.release_year} • {alb.tracks?.length || 0} pistas
                        </p>
                      </button>
                    );
                  })}
                </div>
              </div>
            )}

            {(selectedAlbumId
              ? activeAlbums.filter((a) => a.id === selectedAlbumId)
              : [activeAlbums[0]]
            ).filter(Boolean).map((album) => {
              const displayTitle = album.title?.includes('Sinfonías') ? 'Ms Ambar Aleatorio' : album.title;
              const firstPlayable = album.tracks?.find((t) => Boolean(t.full_audio_url || t.audio_file || t.preview_url));

              return (
                <motion.section
                  key={album.id}
                  initial={{ opacity: 0, y: 40 }}
                  whileInView={{ opacity: 1, y: 0 }}
                  viewport={{ once: true }}
                  className="relative overflow-hidden flex flex-col lg:flex-row items-stretch gap-10 lg:gap-16 amber-glass p-6 sm:p-8 md:p-12 rounded-[3rem] border border-white/10 shadow-2xl"
                >
                  {/* Ambient Blurred Cover Backdrop */}
                  <div
                    className="absolute inset-0 opacity-15 blur-3xl scale-125 pointer-events-none"
                    style={{
                      backgroundImage: `url(${album.cover_url || DEFAULT_COVER})`,
                      backgroundSize: 'cover',
                      backgroundPosition: 'center',
                    }}
                  />

                  {/* Album Cover Container */}
                  <div className="w-full lg:w-5/12 relative z-10 group max-w-md mx-auto lg:max-w-none flex flex-col justify-between gap-5">
                    <div className="relative z-10 aspect-square rounded-[2.5rem] overflow-hidden border border-amber-honey/25 shadow-2xl">
                      <AlbumCoverImage src={album.cover_url} alt={displayTitle} />
                      <div className="absolute inset-0 bg-gradient-to-t from-black/80 via-transparent to-transparent opacity-80 pointer-events-none" />
                      <div className="absolute bottom-6 left-6 right-6 flex justify-between items-end">
                        <span className="text-amber-honey text-xs font-mono font-bold uppercase tracking-widest bg-black/70 backdrop-blur-md px-3.5 py-1.5 rounded-full border border-amber-honey/30">
                          {album.release_year}
                        </span>
                        {firstPlayable && (
                          <button
                            type="button"
                            onClick={() => toggleTrackPlayback(firstPlayable, displayTitle, album.cover_url)}
                            className="inline-flex items-center gap-2 px-4 py-2 rounded-full bg-amber-honey text-black text-[10px] font-black uppercase tracking-wider shadow-xl hover:scale-105 transition-transform"
                          >
                            <Play size={13} fill="currentColor" /> Reproducir
                          </button>
                        )}
                      </div>
                    </div>
                  </div>

                  {/* Album Details & Tracks List */}
                  <div className="relative z-10 flex-1 flex flex-col justify-between">
                    <div>
                      <div className="flex items-center justify-between gap-4 mb-2">
                        <span className="text-amber-honey text-xs font-black tracking-[0.4em] block uppercase opacity-70">
                          Álbum Oficial • {album.tracks?.length || 0} Pistas
                        </span>
                        <button
                          onClick={() => handleSharePage(displayTitle)}
                          className="amber-glass border border-white/15 hover:border-amber-honey px-3 py-1.5 rounded-full text-[9px] font-black uppercase tracking-wider flex items-center gap-1.5 transition-all hover:scale-105 focus:outline-none text-white/80 hover:text-amber-honey"

                          title="Compartir álbum"
                        >
                          <Share2 size={12} /> Compartir
                        </button>
                      </div>

                      <h2 className="text-3xl sm:text-5xl md:text-6xl font-black tracking-tighter mb-4 text-white">
                        {displayTitle}
                      </h2>
                      <p className="opacity-60 mb-8 text-sm md:text-base leading-relaxed">
                        {album.description}
                      </p>

                      {/* Tracklist Container */}
                      <div className="space-y-2 mb-8 max-h-[380px] overflow-y-auto custom-scroll pr-2">
                        {album.tracks.map((track) => {
                          const isCurrent = activeTrack?.id === track.id;
                          const isTrackPlaying = isCurrent && isPlaying;

                          return (
                            <div
                              key={track.id}
                              onClick={() => toggleTrackPlayback(track, displayTitle, album.cover_url)}
                              className={`flex items-center justify-between py-3.5 px-5 rounded-2xl transition-all cursor-pointer border ${isCurrent
                                ? 'bg-amber-honey/20 border-amber-honey text-amber-honey font-bold shadow-lg shadow-amber-honey/10'
                                : 'bg-white/5 border-transparent hover:border-white/15 hover:bg-white/10 text-white/90'
                                }`}
                            >
                              <div className="flex items-center gap-3 sm:gap-4 min-w-0">
                                <button className="w-8 h-8 shrink-0 rounded-full bg-amber-honey/20 border border-amber-honey/40 flex items-center justify-center text-amber-honey focus:outline-none">
                                  {isTrackPlaying ? <Pause size={14} /> : <Play size={14} fill="currentColor" className="ml-0.5" />}
                                </button>
                                <span className="opacity-40 font-mono text-xs shrink-0">
                                  {track.track_number < 10 ? `0${track.track_number}` : track.track_number}
                                </span>
                                <span className="text-xs md:text-sm font-black tracking-tight uppercase truncate">
                                  {track.title}
                                </span>
                                {isTrackPlaying && (
                                  <span className="inline-flex items-end gap-0.5 h-3 shrink-0" aria-hidden="true">
                                    <span className="w-0.5 h-2 bg-amber-honey animate-pulse rounded-full" />
                                    <span className="w-0.5 h-3 bg-amber-honey animate-bounce rounded-full" />
                                    <span className="w-0.5 h-1.5 bg-amber-honey animate-pulse rounded-full" />
                                  </span>
                                )}
                              </div>

                              <div className="flex items-center gap-3 sm:gap-4 text-xs font-mono opacity-75 shrink-0">
                                {(track.full_audio_url || track.audio_file || track.preview_url) && (
                                  <span className="hidden sm:inline-block px-2 py-0.5 rounded-full bg-white/10 text-[9px] font-black uppercase tracking-wider text-amber-honey">
                                    {track.full_audio_url || track.audio_file ? 'Full' : 'Preview 30s'}
                                  </span>
                                )}
                                <span>{track.duration_display || '3:30'}</span>
                                <button
                                  onClick={(e) => {
                                    e.stopPropagation();
                                    handleSharePage(track.title);
                                  }}
                                  className="hover:text-amber-honey transition-colors focus:outline-none"
                                  title="Compartir pista"
                                >
                                  <Share2 size={14} />
                                </button>
                              </div>
                            </div>
                          );
                        })}
                      </div>
                    </div>

                    {/* Direct Official Platform Links Footer */}
                    <div className="pt-4 border-t border-white/10 flex flex-wrap items-center justify-between gap-4 text-[10px] uppercase tracking-widest font-black text-amber-honey">
                      <span>Escuchar álbum completo en perfiles oficiales:</span>
                      <div className="flex items-center gap-3">
                        <a href={album.spotify_url || OFFICIAL_LINKS.spotify} target="_blank" rel="noopener noreferrer" className="hover:text-white transition-colors focus:outline-none">
                          Spotify
                        </a>
                        <a href={OFFICIAL_LINKS.appleMusic} target="_blank" rel="noopener noreferrer" className="hover:text-white transition-colors focus:outline-none">
                          Apple Music
                        </a>
                        <a href={OFFICIAL_LINKS.youtube} target="_blank" rel="noopener noreferrer" className="hover:text-white transition-colors focus:outline-none">
                          YouTube
                        </a>
                      </div>
                    </div>
                    </div>
                  </motion.section>
                );
              })}
            </div>
          )}

          {/* Official Embedded Playlists & Video Widgets Section */}
          <motion.section
            initial={{ opacity: 0, y: 40 }}
            whileInView={{ opacity: 1, y: 0 }}
            viewport={{ once: true }}
            className="mt-20 md:mt-28"
          >
            <div className="flex items-center gap-3 text-amber-honey text-xs font-black uppercase tracking-[0.4em] mb-3">
              <Sparkles size={16} /> DESCUBRE A MS AMBAR
            </div>
            <h2 className="text-3xl sm:text-4xl md:text-5xl font-black tracking-tighter text-white mb-8">
              PLAYLISTS & <span className="text-amber-honey text-glow">VIDEOS</span>
            </h2>

            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 md:gap-8 w-full">
              {playlists && playlists.length > 0 ? (
                playlists.map((pl) => (
                  <IframeErrorBoundary key={pl.id} title={pl.title}>
                    <div className="amber-glass border border-amber-honey/20 hover:border-amber-honey/40 transition-all p-4 sm:p-6 rounded-[2.5rem] shadow-2xl flex flex-col justify-between">
                      <div className="flex items-center justify-between gap-3 mb-4 px-2">
                        <div className="flex items-center gap-2.5">
                          <div className={`w-8 h-8 rounded-full border flex items-center justify-center ${
                            pl.platform === 'spotify' ? 'bg-[#1DB954]/20 border-[#1DB954]/40 text-[#1DB954]' :
                            pl.platform === 'youtube' ? 'bg-red-600/20 border-red-500/40 text-red-500' :
                            pl.platform === 'apple_music' ? 'bg-pink-600/20 border-pink-500/40 text-pink-400' :
                            'bg-cyan-600/20 border-cyan-500/40 text-cyan-400'
                          }`}>
                            {pl.platform === 'spotify' ? <Play size={14} fill="currentColor" className="ml-0.5" /> :
                             pl.platform === 'youtube' ? <Youtube size={16} /> :
                             pl.platform === 'apple_music' ? <Disc size={16} /> :
                             <Music size={16} />}
                          </div>
                          <div>
                            <h3 className="text-sm font-black uppercase text-white tracking-tight">{pl.title}</h3>
                            <p className="text-[10px] font-mono text-amber-honey/70 uppercase">
                              {pl.description || `Ms. Ambar • ${pl.platform}`}
                            </p>
                          </div>
                        </div>
                        {pl.embed_url && (
                          <a
                            href={pl.embed_url}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="text-[10px] font-black uppercase tracking-wider text-amber-honey hover:text-white transition-colors focus:outline-none"
                          >
                            Abrir ↗
                          </a>
                        )}
                      </div>

                      {pl.render_type === 'iframe' && pl.embed_url ? (
                        <div className="w-full rounded-2xl overflow-hidden shadow-inner border border-white/10 bg-black/40 aspect-video lg:h-[352px]">
                          <iframe
                            src={pl.embed_url}
                            width="100%"
                            height="100%"
                            frameBorder="0"
                            allowFullScreen
                            allow="autoplay; clipboard-write; encrypted-media; fullscreen; picture-in-picture; accelerometer; gyroscope; web-share"
                            loading="lazy"
                            title={pl.title}
                            className="w-full h-full rounded-2xl min-h-[220px] sm:min-h-[280px] lg:min-h-[352px]"
                          />
                        </div>
                      ) : (
                        <div className="w-full rounded-2xl p-6 border border-white/10 bg-black/30 text-center">
                          <p className="text-xs text-amber-honey font-mono uppercase">
                            Catálogo sincronizado por API ({pl.external_id || 'Global'})
                          </p>
                        </div>
                      )}
                    </div>
                  </IframeErrorBoundary>
                ))
              ) : (
                <>
                  {/* Spotify Official Playlist Widget Fallback */}
                  <IframeErrorBoundary title="Spotify Playlist">
                    <div className="amber-glass border border-amber-honey/20 hover:border-amber-honey/40 transition-all p-4 sm:p-6 rounded-[2.5rem] shadow-2xl flex flex-col justify-between">
                      <div className="flex items-center justify-between gap-3 mb-4 px-2">
                        <div className="flex items-center gap-2.5">
                          <div className="w-8 h-8 rounded-full bg-[#1DB954]/20 border border-[#1DB954]/40 flex items-center justify-center text-[#1DB954]">
                            <Play size={14} fill="currentColor" className="ml-0.5" />
                          </div>
                          <div>
                            <h3 className="text-sm font-black uppercase text-white tracking-tight">Spotify Playlist</h3>
                            <p className="text-[10px] font-mono text-amber-honey/70 uppercase">Ms. Ambar • Selección Oficial</p>
                          </div>
                        </div>
                        <a
                          href={OFFICIAL_LINKS.spotify}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="text-[10px] font-black uppercase tracking-wider text-amber-honey hover:text-white transition-colors focus:outline-none"
                        >
                          Abrir en App ↗
                        </a>
                      </div>

                      <div className="w-full rounded-2xl overflow-hidden shadow-inner border border-white/10 bg-black/40">
                        <iframe
                          src="https://open.spotify.com/embed/playlist/4SIS3MJKl1MVuumtycPU22?utm_source=generator&theme=0&si=917272ce4bf54736"
                          width="100%"
                          height="352"
                          frameBorder="0"
                          allowFullScreen
                          allow="autoplay; clipboard-write; encrypted-media; fullscreen; picture-in-picture"
                          loading="lazy"
                          title="Spotify Playlist Oficial Ms Ambar"
                          className="w-full rounded-2xl min-h-[320px] sm:min-h-[352px]"
                        />
                      </div>
                      <p className="mt-3 text-[10px] text-[#F4F6F0]/45 font-mono text-center">
                        Inicia sesión en Spotify en tu navegador para escuchar canciones completas dentro del reproductor embebido.
                      </p>
                    </div>
                  </IframeErrorBoundary>

                  {/* YouTube Official Video Series Widget Fallback */}
                  <IframeErrorBoundary title="YouTube Videografía">
                    <div className="amber-glass border border-amber-honey/20 hover:border-amber-honey/40 transition-all p-4 sm:p-6 rounded-[2.5rem] shadow-2xl flex flex-col justify-between">
                      <div className="flex items-center justify-between gap-3 mb-4 px-2">
                        <div className="flex items-center gap-2.5">
                          <div className="w-8 h-8 rounded-full bg-red-600/20 border border-red-500/40 flex items-center justify-center text-red-500">
                            <Youtube size={16} />
                          </div>
                          <div>
                            <h3 className="text-sm font-black uppercase text-white tracking-tight">YouTube Videografía</h3>
                            <p className="text-[10px] font-mono text-amber-honey/70 uppercase">Canal Oficial • Videos & Lives</p>
                          </div>
                        </div>
                        <a
                          href={OFFICIAL_LINKS.youtube}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="text-[10px] font-black uppercase tracking-wider text-amber-honey hover:text-white transition-colors focus:outline-none"
                        >
                          Ver en YouTube ↗
                        </a>
                      </div>

                      <div className="w-full rounded-2xl overflow-hidden shadow-inner border border-white/10 bg-black/40 aspect-video lg:h-[352px]">
                        <iframe
                          src="https://www.youtube.com/embed/videoseries?si=gPM5tQHCXG-Pcxpi&list=PL1imJPq1V79Q72PCZk8bIBwQWW30a0fIP"
                          width="100%"
                          height="100%"
                          frameBorder="0"
                          allowFullScreen
                          allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share"
                          loading="lazy"
                          title="YouTube Videografía Oficial Ms Ambar"
                          className="w-full h-full rounded-2xl min-h-[220px] sm:min-h-[280px] lg:min-h-[352px]"
                        />
                      </div>
                    </div>
                  </IframeErrorBoundary>
                </>
              )}
            </div>
          </motion.section>

      </div>


      {/* Floating Sticky Audio Player Control Bar ("Now Playing") */}
      <NowPlayingPlayer
        activeTrack={activeTrack}
        isPlaying={isPlaying}
        onTogglePlay={toggleTrackPlayback}
        onPrevious={() => {
          const playable = activeAlbums.flatMap((alb) =>
            (alb.tracks || [])
              .filter((t) => Boolean(t.full_audio_url || t.audio_file || t.preview_url))
              .map((t) => ({ track: t, albumTitle: alb.title, coverUrl: alb.cover_url }))
          );
          if (!playable.length || !activeTrack) return;
          const idx = playable.findIndex((p) => p.track.id === activeTrack.id);
          const prevItem = playable[(idx - 1 + playable.length) % playable.length];
          toggleTrackPlayback(prevItem.track, prevItem.albumTitle, prevItem.coverUrl);
        }}
        onNext={() => {
          const playable = activeAlbums.flatMap((alb) =>
            (alb.tracks || [])
              .filter((t) => Boolean(t.full_audio_url || t.audio_file || t.preview_url))
              .map((t) => ({ track: t, albumTitle: alb.title, coverUrl: alb.cover_url }))
          );
          if (!playable.length || !activeTrack) return;
          const idx = playable.findIndex((p) => p.track.id === activeTrack.id);
          const nextItem = playable[(idx + 1) % playable.length];
          toggleTrackPlayback(nextItem.track, nextItem.albumTitle, nextItem.coverUrl);
        }}
        audioRef={audioRef}
      />
    </ThemedSection>
  );
};

interface NowPlayingPlayerProps {
  activeTrack: TrackItem | null;
  isPlaying: boolean;
  onTogglePlay: (track: TrackItem) => void;
  onPrevious?: () => void;
  onNext?: () => void;
  audioRef: React.MutableRefObject<HTMLAudioElement | null>;
}

export const formatTime = (seconds: number): string => {
  if (!seconds || isNaN(seconds) || seconds < 0) return '00:00';
  const mins = Math.floor(seconds / 60);
  const secs = Math.floor(seconds % 60);
  const formattedMins = mins < 10 ? `0${mins}` : `${mins}`;
  const formattedSecs = secs < 10 ? `0${secs}` : `${secs}`;
  return `${formattedMins}:${formattedSecs}`;
};

export const NowPlayingPlayer: React.FC<NowPlayingPlayerProps> = React.memo(({
  activeTrack,
  isPlaying,
  onTogglePlay,
  onPrevious,
  onNext,
  audioRef,
}) => {
  const [currentTime, setCurrentTime] = useState<number>(0);
  const [duration, setDuration] = useState<number>(0);
  const [isDragging, setIsDragging] = useState<boolean>(false);
  const animFrameRef = useRef<number | null>(null);
  const lastUpdateRef = useRef<number>(0);

  useEffect(() => {
    if (activeTrack) {
      setDuration(activeTrack.duration_seconds || 0);
      setCurrentTime(0);
    }
  }, [activeTrack?.id]);

  const updateProgress = useCallback(() => {
    if (audioRef.current && !audioRef.current.paused && !isDragging) {
      const now = performance.now();
      if (now - lastUpdateRef.current >= 40) {
        setCurrentTime(audioRef.current.currentTime || 0);
        if (audioRef.current.duration && !isNaN(audioRef.current.duration)) {
          setDuration(audioRef.current.duration);
        }
        lastUpdateRef.current = now;
      }
      animFrameRef.current = requestAnimationFrame(updateProgress);
    }
  }, [audioRef, isDragging]);

  useEffect(() => {
    if (isPlaying) {
      animFrameRef.current = requestAnimationFrame(updateProgress);
    } else {
      if (animFrameRef.current !== null) {
        cancelAnimationFrame(animFrameRef.current);
        animFrameRef.current = null;
      }
    }

    return () => {
      if (animFrameRef.current !== null) {
        cancelAnimationFrame(animFrameRef.current);
        animFrameRef.current = null;
      }
    };
  }, [isPlaying, updateProgress]);

  useEffect(() => {
    const audio = audioRef.current;
    if (!audio) return;

    const handleLoadedMetadata = () => {
      if (audio.duration && !isNaN(audio.duration)) {
        setDuration(audio.duration);
      }
    };

    const handleTimeUpdate = () => {
      if (!isDragging && audio) {
        setCurrentTime(audio.currentTime || 0);
        if (audio.duration && !isNaN(audio.duration)) {
          setDuration(audio.duration);
        }
      }
    };

    audio.addEventListener('loadedmetadata', handleLoadedMetadata);
    audio.addEventListener('timeupdate', handleTimeUpdate);

    return () => {
      audio.removeEventListener('loadedmetadata', handleLoadedMetadata);
      audio.removeEventListener('timeupdate', handleTimeUpdate);
    };
  }, [audioRef, isDragging, activeTrack?.id]);

  const handleSeekChange = useCallback((e: React.ChangeEvent<HTMLInputElement>) => {
    const newTime = parseFloat(e.target.value);
    setCurrentTime(newTime);
    if (audioRef.current) {
      audioRef.current.currentTime = newTime;
    }
  }, [audioRef]);

  const handleSeekMouseDown = useCallback(() => {
    setIsDragging(true);
  }, []);

  const handleSeekMouseUp = useCallback(() => {
    setIsDragging(false);
  }, []);

  if (!activeTrack) return null;

  const coverSrc = activeTrack.cover_url || activeTrack.image_url || DEFAULT_COVER;
  const totalDuration = duration || activeTrack.duration_seconds || 0;
  const progressPercent = totalDuration > 0 ? Math.min(100, (currentTime / totalDuration) * 100) : 0;

  return (
    <AnimatePresence>
      <motion.div
        initial={{ y: 100, opacity: 0 }}
        animate={{ y: 0, opacity: 1 }}
        exit={{ y: 100, opacity: 0 }}
        className="fixed bottom-6 left-6 right-6 md:left-auto md:right-10 md:w-[420px] z-[120] amber-glass p-5 rounded-3xl border border-amber-honey/40 shadow-2xl flex flex-col gap-4 backdrop-blur-xl"
        data-testid="now-playing-bar"
      >
        <div className="flex items-center justify-between gap-4">
          <div className="flex items-center gap-3.5 truncate">
            <div className="w-12 h-12 rounded-2xl overflow-hidden border border-amber-honey/30 shrink-0 relative shadow-md">
              <img
                src={coverSrc}
                alt={activeTrack.title}
                className="w-full h-full object-cover"
                onError={(e) => {
                  (e.target as HTMLImageElement).src = DEFAULT_COVER;
                }}
              />
              <div className="absolute inset-0 bg-black/30 flex items-center justify-center">
                <Volume2 size={18} className={`text-amber-honey ${isPlaying ? 'animate-bounce' : ''}`} />
              </div>
            </div>
            <div className="truncate">
              <p className="text-xs font-black uppercase text-white truncate tracking-tight" data-testid="now-playing-title">
                {activeTrack.title}
              </p>
              <p className="text-[10px] font-mono text-amber-honey/90 uppercase tracking-wider truncate" data-testid="now-playing-album">
                {activeTrack.album_title || 'Álbum Oficial'}
              </p>
            </div>
          </div>

          <div className="flex items-center gap-1.5 shrink-0">
            {onPrevious && (
              <button
                onClick={onPrevious}
                aria-label="Pista anterior"
                className="w-9 h-9 rounded-xl bg-white/5 hover:bg-white/10 border border-white/10 text-[#F4F6F0]/80 flex items-center justify-center transition-colors"
              >
                <SkipBack size={15} />
              </button>
            )}
            <button
              onClick={() => onTogglePlay(activeTrack)}
              aria-label={isPlaying ? 'Pausar' : 'Reproducir'}
              className="w-11 h-11 rounded-2xl bg-amber-honey text-black flex items-center justify-center hover:scale-105 transition-transform focus:outline-none shrink-0 shadow-lg shadow-amber-honey/20"
              data-testid="now-playing-toggle"
            >
              {isPlaying ? <Pause size={18} /> : <Play size={18} fill="currentColor" className="ml-0.5" />}
            </button>
            {onNext && (
              <button
                onClick={onNext}
                aria-label="Siguiente pista"
                className="w-9 h-9 rounded-xl bg-white/5 hover:bg-white/10 border border-white/10 text-[#F4F6F0]/80 flex items-center justify-center transition-colors"
              >
                <SkipForward size={15} />
              </button>
            )}
          </div>
        </div>

        <div className="w-full space-y-1.5">
          <div className="relative flex items-center">
            <input
              type="range"
              min={0}
              max={totalDuration || 100}
              step={0.1}
              value={currentTime}
              onChange={handleSeekChange}
              onMouseDown={handleSeekMouseDown}
              onMouseUp={handleSeekMouseUp}
              onTouchStart={handleSeekMouseDown}
              onTouchEnd={handleSeekMouseUp}
              aria-label="Barra de progreso"
              data-testid="seek-bar"
              className="w-full h-2 bg-white/20 rounded-lg appearance-none cursor-pointer accent-amber-honey focus:outline-none focus:ring-1 focus:ring-amber-honey/50"
              style={{
                background: `linear-gradient(to right, #E5A93B ${progressPercent}%, rgba(255, 255, 255, 0.2) ${progressPercent}%)`
              }}
            />
          </div>
          <div className="flex justify-between text-[10px] font-mono text-amber-honey/90 font-bold px-0.5">
            <span data-testid="current-time">{formatTime(currentTime)}</span>
            <span data-testid="total-duration">{formatTime(totalDuration)}</span>
          </div>
        </div>
      </motion.div>
    </AnimatePresence>
  );
});
NowPlayingPlayer.displayName = 'NowPlayingPlayer';

export default MusicPage;
