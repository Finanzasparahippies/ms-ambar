import logging
import re
import time
from urllib.parse import urlencode
import requests
from django.conf import settings
from django.core.cache import cache
from .models import Album, Track, MusicConfig

logger = logging.getLogger('apps.music')

CACHE_TTL_SECONDS = 86400  # 24 Horas TTL para Rate Limiting y Cuota Anti-Exhaustion
SPOTIFY_TOKEN_TTL_SECONDS = 3500  # 58 minutos TTL para Bearer token OAuth de Spotify


def sanitize_sensitive_info(text):
    """
    Sanitiza cadenas redactando o enmascarando API Keys, tokens OAuth y client secrets
    para evitar fugas de información sensible en los logs de producción.
    """
    if not text:
        return ""
    text_str = str(text)
    # Redact Bearer tokens
    text_str = re.sub(r'(Bearer\s+)[A-Za-z0-9\-\._~\+\/]+=*', r'\1[REDACTED_TOKEN]', text_str, flags=re.IGNORECASE)
    # Redact secret/key query params and credentials
    text_str = re.sub(r'((?:key|secret|token|api_key|client_secret)=)[^&\s]+', r'\1[REDACTED]', text_str, flags=re.IGNORECASE)
    return text_str


class MusicIngestionService:
    """
    Servicio Centralizado de Ingesta Multi-Plataforma, Caché de Tokens y Rate Limiting para Ms Ambar.
    Conectores para Spotify, iTunes/Apple Music, YouTube / YouTube Music y Amazon Music.
    """

    @staticmethod
    def get_spotify_access_token():
        """
        Obtiene y almacena en caché de Django el token Bearer OAuth de Spotify usando Client Credentials Flow.
        TTL de 3500 segundos para evitar llamadas de autenticación repetitivas.
        """
        cache_key = "spotify_access_token"
        token = cache.get(cache_key)
        if token:
            return token

        try:
            config = MusicConfig.get_solo()
            client_id = (config.spotify_client_id if config.spotify_client_id else getattr(settings, 'SPOTIFY_CLIENT_ID', '')).strip()
            client_secret = (config.spotify_client_secret if config.spotify_client_secret else getattr(settings, 'SPOTIFY_CLIENT_SECRET', '')).strip()
        except Exception as err:
            logger.warning(f"[MusicIngestionService] No se pudo obtener MusicConfig solo instance para Spotify, usando settings: {err}")
            client_id = getattr(settings, 'SPOTIFY_CLIENT_ID', '')
            client_secret = getattr(settings, 'SPOTIFY_CLIENT_SECRET', '')

        if not client_id or not client_secret or client_id.startswith('mock_'):
            logger.info("[MusicIngestionService] Spotify Client ID/Secret son mock o vacíos. Omitiendo OAuth real.")
            return None

        auth_url = "https://accounts.spotify.com/api/token"
        try:
            res = requests.post(
                auth_url,
                data={"grant_type": "client_credentials"},
                auth=(client_id, client_secret),
                timeout=5
            )
            if res.status_code == 200:
                token_data = res.json()
                access_token = token_data.get("access_token")
                expires_in = token_data.get("expires_in", SPOTIFY_TOKEN_TTL_SECONDS)
                ttl = max(60, expires_in - 100)
                cache.set(cache_key, access_token, ttl)
                logger.info(f"[MusicIngestionService] Token OAuth de Spotify obtenido exitosamente y almacenado en caché (TTL: {ttl}s).")
                return access_token
            else:
                logger.warning(f"[MusicIngestionService] Fallo al autenticar en Spotify OAuth (HTTP status: {res.status_code}).")
        except Exception as err:
            logger.error(f"[MusicIngestionService] Error obteniendo Spotify Access Token: {sanitize_sensitive_info(err)}")
        return None

    @staticmethod
    def fetch_spotify_catalog(artist_name="Ms Ambar"):
        """
        Obtiene canciones y álbumes desde la API Oficial de Spotify con caché de 24h.
        """
        cache_key = f"spotify_catalog_{artist_name.replace(' ', '_').lower()}"
        cached_data = cache.get(cache_key)
        if cached_data is not None:
            logger.info(f"[MusicIngestionService] Retornando catálogo de Spotify para '{artist_name}' desde caché.")
            return cached_data

        token = MusicIngestionService.get_spotify_access_token()
        if not token:
            cache.set(cache_key, [], CACHE_TTL_SECONDS)
            return []

        search_url = "https://api.spotify.com/v1/search"
        headers = {"Authorization": f"Bearer {token}"}
        params = {"q": f"artist:{artist_name}", "type": "album,track", "limit": 20}

        try:
            res = requests.get(search_url, headers=headers, params=params, timeout=5)
            if res.status_code == 200:
                data = res.json()
                cache.set(cache_key, data, CACHE_TTL_SECONDS)
                logger.info(f"[MusicIngestionService] Catálogo de Spotify obtenido con éxito para '{artist_name}'.")
                return data
            elif res.status_code == 429:
                logger.warning("[MusicIngestionService] Rate limit alcanzado en Spotify API (HTTP 429). Usando respuesta vacía o caché.")
            else:
                logger.warning(f"[MusicIngestionService] Respuesta inesperada de Spotify API (HTTP {res.status_code}).")
        except Exception as err:
            logger.error(f"[MusicIngestionService] Error consultando Spotify API: {sanitize_sensitive_info(err)}")

        return []

    @staticmethod
    def _get_spotify_credentials():
        try:
            config = MusicConfig.get_solo()
            client_id = (config.spotify_client_id if config.spotify_client_id else getattr(settings, 'SPOTIFY_CLIENT_ID', '')).strip()
            client_secret = (config.spotify_client_secret if config.spotify_client_secret else getattr(settings, 'SPOTIFY_CLIENT_SECRET', '')).strip()
        except Exception as err:
            logger.warning(f"[MusicIngestionService] Error leyendo MusicConfig para Spotify: {err}")
            client_id = getattr(settings, 'SPOTIFY_CLIENT_ID', '').strip()
            client_secret = getattr(settings, 'SPOTIFY_CLIENT_SECRET', '').strip()
        return client_id, client_secret

    @staticmethod
    def build_spotify_oauth_authorize_url(state: str) -> str:
        client_id, _ = MusicIngestionService._get_spotify_credentials()
        if not client_id or client_id.startswith('mock_'):
            raise ValueError("SPOTIFY_CLIENT_ID no está configurado.")
        redirect_uri = getattr(settings, 'SPOTIFY_REDIRECT_URI', 'https://msambar.com/callback')
        params = urlencode({
            "client_id": client_id,
            "response_type": "code",
            "redirect_uri": redirect_uri,
            "scope": "user-read-email user-read-private",
            "state": state,
        })
        return f"https://accounts.spotify.com/authorize?{params}"

    @staticmethod
    def exchange_spotify_oauth_code(code: str) -> dict:
        client_id, client_secret = MusicIngestionService._get_spotify_credentials()
        if not client_id or not client_secret or client_id.startswith('mock_'):
            raise ValueError("Credenciales de Spotify no configuradas.")
        redirect_uri = getattr(settings, 'SPOTIFY_REDIRECT_URI', 'https://msambar.com/callback')
        res = requests.post(
            "https://accounts.spotify.com/api/token",
            data={
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": redirect_uri,
            },
            auth=(client_id, client_secret),
            timeout=8,
        )
        if res.status_code != 200:
            raise RuntimeError(f"Spotify OAuth rechazó el código (HTTP {res.status_code}).")
        payload = res.json()
        access_token = payload.get("access_token")
        expires_in = int(payload.get("expires_in") or 3600)
        if access_token:
            cache.set("spotify_oauth_user_token", access_token, max(60, expires_in - 60))
        return {
            "connected": bool(access_token),
            "expires_in": expires_in,
            "scope": payload.get("scope", ""),
        }

    @staticmethod
    def fetch_spotify_artist_discography(artist_id=None):
        """
        Obtiene los álbumes, sencillos y pistas reales de Ms Ambar desde Spotify Web API
        usando el Artist ID oficial y Client Credentials Flow.
        """
        target_artist_id = (artist_id or getattr(settings, 'SPOTIFY_ARTIST_ID', '0jgJv4J29BJiJu1luw2SdA')).strip()
        cache_key = f"spotify_artist_discography_{target_artist_id}"
        cached = cache.get(cache_key)
        if cached is not None:
            return cached

        token = MusicIngestionService.get_spotify_access_token()
        if not token or not target_artist_id:
            return []

        headers = {"Authorization": f"Bearer {token}"}
        albums_url = f"https://api.spotify.com/v1/artists/{target_artist_id}/albums"
        try:
            res = requests.get(
                albums_url,
                headers=headers,
                params={"include_groups": "album,single", "market": "MX", "limit": 15},
                timeout=8,
            )
            if res.status_code != 200:
                logger.warning(f"[MusicIngestionService] Spotify artist albums HTTP {res.status_code}")
                return []

            items = res.json().get("items", [])
            enriched_albums = []
            seen_names = set()
            for alb in items:
                alb_id = alb.get("id")
                alb_name = (alb.get("name") or "").strip()
                if not alb_id or not alb_name or alb_name.lower() in seen_names:
                    continue
                seen_names.add(alb_name.lower())

                tracks_res = requests.get(
                    f"https://api.spotify.com/v1/albums/{alb_id}/tracks",
                    headers=headers,
                    params={"market": "MX", "limit": 50},
                    timeout=8,
                )
                tracks = tracks_res.json().get("items", []) if tracks_res.status_code == 200 else []
                alb_copy = dict(alb)
                alb_copy["tracks_items"] = tracks
                enriched_albums.append(alb_copy)

            cache.set(cache_key, enriched_albums, CACHE_TTL_SECONDS)
            logger.info(f"[MusicIngestionService] Discografía oficial de Spotify obtenida: {len(enriched_albums)} lanzamientos.")
            return enriched_albums
        except Exception as err:
            logger.error(f"[MusicIngestionService] Error consultando discografía de Spotify: {sanitize_sensitive_info(err)}")
            return []

    @staticmethod
    def fetch_itunes_tracks(artist_name="Ms Ambar"):
        """
        Obtiene canciones y previsualizaciones reales desde iTunes Search API con caché de 24h.
        Evita bloqueos de cuota o rate limits externos con exponencial backoff ante fallos.
        """
        cache_key = f"itunes_tracks_{artist_name.replace(' ', '_').lower()}"
        cached_data = cache.get(cache_key)
        if cached_data is not None:
            logger.info(f"[MusicIngestionService] Retornando canciones de iTunes para '{artist_name}' desde la caché de Django.")
            return cached_data

        url = getattr(settings, 'ITUNES_SEARCH_URL', 'https://itunes.apple.com/search')
        try:
            config = MusicConfig.get_solo()
            region = config.apple_music_region or "us"
        except Exception as err:
            logger.warning(f"[MusicIngestionService] No se pudo obtener MusicConfig solo instance para iTunes region: {err}")
            region = "us"

        params = {"term": artist_name, "entity": "song", "limit": 25, "country": region}
        
        # Exponential backoff retry logic (max 2 retries)
        for attempt in range(2):
            try:
                res = requests.get(url, params=params, timeout=5)
                if res.status_code == 200:
                    results = res.json().get("results", [])
                    cache.set(cache_key, results, CACHE_TTL_SECONDS)
                    logger.info(f"[MusicIngestionService] {len(results)} pistas recuperadas desde iTunes API para '{artist_name}'.")
                    return results
                else:
                    logger.warning(f"[MusicIngestionService] iTunes API respondió con HTTP status {res.status_code} en intento {attempt+1}.")
            except Exception as err:
                logger.error(f"[MusicIngestionService] Intento {attempt+1} falló al conectar con iTunes API para '{artist_name}': {sanitize_sensitive_info(err)}")
                time.sleep(0.2 * (2 ** attempt))

        cache.set(cache_key, [], CACHE_TTL_SECONDS)
        return []

    @staticmethod
    def fetch_youtube_tracks(query="Ms Ambar"):
        """
        Obtiene videos y tracks oficiales desde YouTube Data API v3 con caché de 24h.
        """
        cache_key = f"youtube_tracks_{query.replace(' ', '_').lower()}"
        cached_data = cache.get(cache_key)
        if cached_data is not None:
            logger.info(f"[MusicIngestionService] Retornando videos de YouTube para '{query}' desde la caché de Django.")
            return cached_data

        try:
            config = MusicConfig.get_solo()
            api_key = (config.youtube_api_key if config.youtube_api_key else getattr(settings, 'YOUTUBE_API_KEY', '')).strip()
        except Exception as err:
            logger.warning(f"[MusicIngestionService] No se pudo obtener MusicConfig solo instance para YouTube: {err}")
            api_key = getattr(settings, 'YOUTUBE_API_KEY', '')

        if not api_key or api_key.startswith('mock_'):
            logger.info("[MusicIngestionService] YouTube API Key es mock o vacía. Omitiendo consulta externa.")
            cache.set(cache_key, [], CACHE_TTL_SECONDS)
            return []

        url = "https://www.googleapis.com/youtube/v3/search"
        params = {
            "part": "snippet",
            "q": query,
            "type": "video",
            "key": api_key,
            "maxResults": 15
        }
        try:
            res = requests.get(url, params=params, timeout=5)
            if res.status_code == 200:
                items = res.json().get("items", [])
                cache.set(cache_key, items, CACHE_TTL_SECONDS)
                logger.info(f"[MusicIngestionService] {len(items)} resultados de YouTube obtendidos para '{query}'.")
                return items
            else:
                logger.warning(f"[MusicIngestionService] YouTube API respondió con HTTP status {res.status_code}.")
        except Exception as err:
            logger.error(f"[MusicIngestionService] Error al conectar con YouTube Data API: {sanitize_sensitive_info(err)}")

        cache.set(cache_key, [], CACHE_TTL_SECONDS)
        return []

    @staticmethod
    def sync_platform_metadata(query="Ms Ambar"):
        """
        Sincroniza y normaliza metadatos desde conectores externos (iTunes, Spotify, YouTube, Amazon)
        poblando únicamente la música REAL de Ms Ambar e eliminando álbumes falsos de prueba.
        """
        logger.info(f"[MusicIngestionService] Iniciando sincronización de metadatos musicales para consulta: '{query}'.")
        # Eliminar álbumes falsos de prueba obsoletos
        deleted_albums, _ = Album.objects.filter(title__in=["Eclipse", "Ambar Vision", "Desierto de Cristal", "Sinfonías de Ámbar"]).delete()
        deleted_tracks, _ = Track.objects.filter(preview_url__icontains="soundhelix.com").delete()
        if deleted_albums or deleted_tracks:
            logger.info(f"[MusicIngestionService] Eliminados {deleted_albums} álbumes y {deleted_tracks} pistas ficticias de prueba.")

        itunes_results = MusicIngestionService.fetch_itunes_tracks(query)
        spotify_albums = MusicIngestionService.fetch_spotify_artist_discography()
        _ = MusicIngestionService.fetch_youtube_tracks(query)

        # Mapa auxiliar de previews de iTunes por título normalizado
        itunes_preview_map = {}
        for item in itunes_results:
            t_name = (item.get("trackName") or "").strip().lower()
            p_url = item.get("previewUrl")
            if t_name and p_url and t_name not in itunes_preview_map:
                itunes_preview_map[t_name] = p_url

        if spotify_albums:
            last_album = None
            for sp_alb in spotify_albums:
                sp_id = sp_alb.get("id")
                title = (sp_alb.get("name") or "Lanzamiento Ms Ambar").strip()
                release_date_str = sp_alb.get("release_date") or ""
                release_year = release_date_str[:4] if len(release_date_str) >= 4 else "2026"
                parsed_release_date = release_date_str if len(release_date_str) == 10 else None
                images = sp_alb.get("images") or []
                cover_url = images[0].get("url") if images else "https://images.unsplash.com/photo-1614613535308-eb5fbd3d2c17?w=800&q=80"
                sp_url = (sp_alb.get("external_urls") or {}).get("spotify") or "https://open.spotify.com/artist/0jgJv4J29BJiJu1luw2SdA"
                album_type = sp_alb.get("album_type", "single")

                album_obj, _ = Album.objects.update_or_create(
                    spotify_id=sp_id,
                    defaults={
                        "title": title,
                        "release_year": release_year,
                        "release_date": parsed_release_date,
                        "cover_url": cover_url,
                        "description": f"{'Álbum' if album_type == 'album' else 'Sencillo'} oficial de Ms. Ambar ({release_year}).",
                        "spotify_url": sp_url,
                        "apple_music_url": "https://music.apple.com/us/artist/ms-ambar/1565253542",
                        "youtube_url": "https://www.youtube.com/c/ambarcarvajal",
                        "youtube_music_url": "https://music.youtube.com/@Ms.AmbarOficial",
                        "amazon_music_url": "https://music.amazon.com/artists/B09S6TLQ5B/ms-ambar",
                    },
                )
                for idx, trk in enumerate(sp_alb.get("tracks_items") or [], start=1):
                    trk_id = trk.get("id")
                    trk_title = (trk.get("name") or f"Pista {idx}").strip()
                    duration = max(1, (trk.get("duration_ms") or 210000) // 1000)
                    preview = trk.get("preview_url") or itunes_preview_map.get(trk_title.lower())
                    if not trk_id:
                        continue
                    Track.objects.update_or_create(
                        spotify_id=trk_id,
                        defaults={
                            "album": album_obj,
                            "title": trk_title,
                            "track_number": trk.get("track_number") or idx,
                            "duration_seconds": duration,
                            "preview_url": preview,
                            "is_single": album_type == "single",
                        },
                    )
                last_album = album_obj
            if last_album:
                logger.info(f"[MusicIngestionService] Sincronización Spotify completada: {len(spotify_albums)} lanzamientos reales.")
                return last_album

        if not itunes_results:
            existing = Album.objects.filter(title="Ms Ambar Aleatorio").first()
            if existing:
                logger.info(f"[MusicIngestionService] Retornando álbum de catálogo existente ID={existing.id}.")
                return existing
            # Si no hay resultados de iTunes, retornar o crear álbum sin pistas falsas
            alb, created = Album.objects.get_or_create(
                itunes_id=f"itunes_album_{query.replace(' ', '_').lower()}",
                defaults={
                    "title": "Ms Ambar Aleatorio",
                    "release_year": "2026",
                    "cover_url": "https://images.unsplash.com/photo-1614613535308-eb5fbd3d2c17?w=800&q=80",
                    "description": "Catálogo oficial de sencillos y lanzamientos en vivo de Ms. Ambar.",
                    "spotify_url": "https://open.spotify.com",
                    "apple_music_url": "https://music.apple.com",
                    "youtube_url": "https://youtube.com",
                    "youtube_music_url": "https://music.youtube.com",
                    "amazon_music_url": "https://music.amazon.com",
                }
            )
            logger.info(f"[MusicIngestionService] Álbum por defecto creado={'Sí' if created else 'No'} ID={alb.id}.")
            return alb

        first_cover = next((item.get("artworkUrl100", "").replace("100x100bb", "600x600bb") for item in itunes_results if item.get("artworkUrl100")), "https://images.unsplash.com/photo-1614613535308-eb5fbd3d2c17?w=800&q=80")

        album_obj, created = Album.objects.update_or_create(
            itunes_id=f"itunes_album_{query.replace(' ', '_').lower()}",
            defaults={
                "title": "Ms Ambar Aleatorio",
                "release_year": "2026",
                "cover_url": first_cover,
                "description": "Recopilación oficial de sencillos y colecciones acústicas de Ms. Ambar.",
                "spotify_url": "https://open.spotify.com",
                "apple_music_url": "https://music.apple.com",
                "youtube_url": "https://youtube.com",
                "youtube_music_url": "https://music.youtube.com",
                "amazon_music_url": "https://music.amazon.com",
                "spotify_id": f"sp_album_{query.replace(' ', '_').lower()}",
                "youtube_id": f"yt_album_{query.replace(' ', '_').lower()}",
            }
        )

        synced_tracks = []
        for idx, item in enumerate(itunes_results, start=1):
            track_title = item.get("trackName") or f"Pista {idx}"
            duration = (item.get("trackTimeMillis") or 210000) // 1000
            preview = item.get("previewUrl")
            it_id = str(item.get("trackId", idx))

            track_obj, _ = Track.objects.update_or_create(
                itunes_id=f"it_{it_id}",
                defaults={
                    "album": album_obj,
                    "title": track_title,
                    "track_number": idx,
                    "duration_seconds": duration,
                    "preview_url": preview,
                    "spotify_id": f"sp_{it_id}",
                    "youtube_id": f"yt_{it_id}",
                    "is_single": True
                }
            )
            synced_tracks.append(track_obj)

        logger.info(f"[MusicIngestionService] Sincronización multi-plataforma exitosa para '{query}'. Álbum ID={album_obj.id} ('{album_obj.title}'), Pistas sincronizadas: {len(synced_tracks)}.")
        return album_obj

    @staticmethod
    def seed_initial_discography():
        """
        Poblamiento inicial de música REAL de Ms Ambar consumiendo las APIs oficiales.
        Elimina datos falsos o ficticios.
        """
        logger.info("[MusicIngestionService] Ejecutando seed inicial de discografía.")
        return MusicIngestionService.sync_platform_metadata("Ms Ambar")

    @staticmethod
    def check_api_health():
        """
        Verifica el estado operativo de las credenciales de API externas (Spotify, YouTube, iTunes)
        ejecutando consultas livianas de prueba sin agotar la cuota de rate limiting.
        """
        try:
            config = MusicConfig.get_solo()
        except Exception as err:
            logger.warning(f"[MusicIngestionService] No se pudo obtener MusicConfig solo instance en check_api_health: {err}")
            config = None

        results = {
            "spotify": {"ok": False, "message": "No configurado"},
            "youtube": {"ok": False, "message": "No configurado"},
            "itunes": {"ok": True, "message": "API pública gratuita activa (sin API Key)"}
        }

        # Validar Spotify Credentials
        sp_id = (config.spotify_client_id if config and config.spotify_client_id else getattr(settings, 'SPOTIFY_CLIENT_ID', '')).strip()
        sp_sec = (config.spotify_client_secret if config and config.spotify_client_secret else getattr(settings, 'SPOTIFY_CLIENT_SECRET', '')).strip()

        if sp_id and sp_sec and not sp_id.startswith('mock_'):
            try:
                res = requests.post(
                    "https://accounts.spotify.com/api/token",
                    data={"grant_type": "client_credentials"},
                    auth=(sp_id, sp_sec),
                    timeout=5
                )
                if res.status_code == 200:
                    results["spotify"] = {"ok": True, "message": "Credenciales OAuth de Spotify activas y válidas"}
                else:
                    results["spotify"] = {"ok": False, "message": f"Fallo de autenticación Spotify (HTTP {res.status_code})"}
            except Exception as err:
                results["spotify"] = {"ok": False, "message": f"Error de conexión a Spotify: {sanitize_sensitive_info(err)}"}
        elif sp_id.startswith('mock_'):
            results["spotify"] = {"ok": True, "message": "Modo demostración / mock activo"}

        # Validar YouTube API Key
        yt_key = (config.youtube_api_key if config and config.youtube_api_key else getattr(settings, 'YOUTUBE_API_KEY', '')).strip()
        if yt_key and not yt_key.startswith('mock_'):
            try:
                res = requests.get(
                    "https://www.googleapis.com/youtube/v3/search",
                    params={"part": "snippet", "q": "Ms Ambar", "maxResults": 1, "key": yt_key},
                    timeout=5
                )
                if res.status_code == 200:
                    results["youtube"] = {"ok": True, "message": "API Key de YouTube activa y válida"}
                elif res.status_code in [400, 403]:
                    results["youtube"] = {"ok": False, "message": f"Clave de YouTube inválida o cuota de API excedida (HTTP {res.status_code})"}
                else:
                    results["youtube"] = {"ok": False, "message": f"Respuesta inesperada de YouTube (HTTP {res.status_code})"}
            except Exception as err:
                results["youtube"] = {"ok": False, "message": f"Error de conexión a YouTube: {sanitize_sensitive_info(err)}"}
        elif yt_key.startswith('mock_'):
            results["youtube"] = {"ok": True, "message": "Modo demostración / mock activo"}

        return results

