# Sistema de Diseño y Tema Global (`ms-ambar`)

## 1. Visión General de Arquitectura
El sistema de temas de `ms-ambar` opera con una arquitectura **Database-First + Zero-Flicker Root Hydration**:
1. **Fuente de Verdad en Base de Datos (`SiteSettings`)**: Todos los tokens de diseño globales residen en el modelo singleton `SiteSettings` (`pk=1`).
2. **API Pública Cacheada y Mutación RBAC**:
   - `GET /api/theme/current/` — Público (`AllowAny`), cacheado en Redis (`ms_ambar_theme_current_v1`, TTL 24h) con cabecera `Cache-Control: public, max-age=60, stale-while-revalidate=300`.
   - `PATCH /api/theme/current/` — Protegido (`IsAdminUser`), valida estrictamente colores HEX, enums y URLs, guarda en PostgreSQL e invalida automáticamente las claves de caché (`ms_ambar_theme_current_v1` y `ms_ambar_active_theme_global`).
   - `POST /api/theme/reset/` — Protegido (`IsAdminUser`), restaura todos los tokens al preset ejecutivo por defecto (*Ámbar Imperial*) e invalida caché.
   - Compatibilidad legacy: `GET /api/tickets/theme/active/` ahora respeta `SiteSettings` cuando no se solicita un `?event_id=` o `?slug=` específico.
3. **Hidratación Sin Parpadeos (Zero Flash of Unstyled Theme)**:
   - `frontend/src/pages/_document.tsx` ejecuta un script síncrono mínimo en `<Head>` que lee el último snapshot publicado (`ms_ambar_published_theme_v3`), valida cada color contra `/^#[0-9A-Fa-f]{6}$/` e inyecta las variables CSS en `document.documentElement` antes del primer render.
   - `EventThemeContextProvider` consulta `GET /api/theme/current/`, actualiza el DOM y sincroniza el snapshot publicado.

---

## 2. Tokens Semánticos CSS (`:root`)

| Variable CSS | Propósito | Valor por Defecto (*Ámbar Imperial*) |
| :--- | :--- | :--- |
| `--color-bg-primary` | Fondo principal de página | `#080C0A` |
| `--color-bg-surface` | Fondo de tarjetas, modales y barra | `#0C0F0D` |
| `--color-text-primary` | Color de texto principal | `#F4F6F0` |
| `--color-text-muted` | Texto secundario / metadatos | `#9CA3AF` |
| `--color-accent` | Acento primario, CTAs y focos | `#E5A93B` |
| `--color-accent-hover` | Estado hover de acentos | `#FFC048` |
| `--color-accent-secondary` | Acento secundario | `#22A6B7` |
| `--font-heading` | Pila tipográfica para títulos (`h1`–`h6`) | `'Cormorant Garamond', Georgia, serif` |
| `--font-body` | Pila tipográfica para cuerpo | `'Outfit', 'Inter', sans-serif` |
| `--radius-card` | Radio de tarjetas (`sharp`/`modern`/`soft`/`pill`) | `20px` |
| `--radius-button` | Radio de botones | `16px` |
| `--surface-blur` | Intensidad de glassmorphism | `12px` |

---

## 3. Presets Ejecutivos Disponibles

| ID | Nombre | Fondo | Superficie | Acento | Radio / Superficie |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `ambar-imperial` | Ámbar Imperial | `#080C0A` | `#0C0F0D` | `#E5A93B` | `soft` / `glass_subtle` |
| `obsidian-nocturno` | Obsidian Nocturno | `#050507` | `#101016` | `#A78BFA` | `modern` / `glass_deep` |
| `marfil-editorial` | Marfil Editorial | `#F7F4EE` | `#FFFFFF` | `#9A5B13` | `sharp` / `solid` |
| `bronce-grafito` | Bronce & Grafito | `#121212` | `#1C1B19` | `#D49B54` | `soft` / `glass_subtle` |

---

## 4. Seguridad (AppSec Hardening)
- **Cero Inyección CSS/XSS**: No se inyecta CSS crudo escrito por el usuario en etiquetas `<style>`. El sanitizador del frontend y `SiteThemeConfigSerializer` bloquean tokens peligrosos (`javascript:`, `expression(`, `data:`, `@import`, `<script`).
- **Validación Estricta HEX**: Todo color se valida en backend contra `^#[0-9A-Fa-f]{6}$` (`400 Bad Request` si falla).
- **Listas Blancas (Enums)**: `preset_name`, `font_heading`, `font_body`, `border_radius_scale`, `surface_style` y `button_variant` solo aceptan valores predefinidos en `SiteThemeConfigSerializer`.
- **URLs Seguras**: `logo_url` y `favicon_url` solo aceptan rutas relativas seguras (`/…` sin `//`) o URLs `https://`.
- **Control de Acceso (RBAC)**: Solo administradores autenticados (`IsAdminUser`) pueden ejecutar `PATCH /api/theme/current/` o `POST /api/theme/reset/` (`401`/`403` para usuarios no autorizados).
