import { Html, Head, Main, NextScript } from "next/document";

export default function Document() {
  return (
    <Html lang="es">
      <Head>
        <link rel="icon" href="/favicon.ico" />
        <link rel="apple-touch-icon" href="/icon-192x192.png" />
        <link rel="manifest" href="/manifest.json" />
        <link rel="preconnect" href="https://fonts.googleapis.com" />
        <link rel="preconnect" href="https://fonts.gstatic.com" crossOrigin="anonymous" />
        <link href="https://fonts.googleapis.com/css2?family=Cormorant+Garamond:ital,wght@0,400;0,600;0,700;1,400&family=Outfit:wght@400;600;800&family=Inter:wght@400;600;700&family=Cinzel:wght@400;700;900&family=Syne:wght@400;700&family=DM+Sans:wght@400;500;700&family=Plus+Jakarta+Sans:wght@400;600;700&display=swap" rel="stylesheet" />
        <script
          dangerouslySetInnerHTML={{
            __html: `(function(){try{var r=localStorage.getItem('ms_ambar_published_theme_v3');if(!r)return;var t=JSON.parse(r);var h=/^#[0-9A-Fa-f]{6}$/;var s=document.documentElement.style;function rgb(x){var n=parseInt(x.slice(1),16);return((n>>16)&255)+' '+((n>>8)&255)+' '+(n&255);}if(h.test(t.bgPrimary)){s.setProperty('--color-bg-primary',t.bgPrimary);s.setProperty('--background-start',t.bgPrimary);s.setProperty('--color-bg-start-rgb',rgb(t.bgPrimary));}if(h.test(t.bgSurface)){s.setProperty('--color-bg-surface',t.bgSurface);s.setProperty('--card-bg',t.bgSurface);s.setProperty('--color-card-rgb',rgb(t.bgSurface));}if(h.test(t.textPrimary)){s.setProperty('--color-text-primary',t.textPrimary);s.setProperty('--text-color',t.textPrimary);s.setProperty('--color-text-rgb',rgb(t.textPrimary));}if(h.test(t.textMuted)){s.setProperty('--color-text-muted',t.textMuted);}if(h.test(t.accentPrimary)){s.setProperty('--color-accent',t.accentPrimary);s.setProperty('--primary-color',t.accentPrimary);s.setProperty('--color-primary-rgb',rgb(t.accentPrimary));s.setProperty('--color-honey-rgb',rgb(t.accentPrimary));}}catch(e){}})();`,
          }}
        />
      </Head>
      <body className="antialiased">
        <Main />
        <NextScript />
      </body>
    </Html>
  );
}
