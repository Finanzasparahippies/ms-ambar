import { AnimatePresence, motion } from 'framer-motion';
import { Camera, Layers, LogOut, Menu, Shield, ShoppingBag, X } from 'lucide-react';
import Link from 'next/link';
import { useRouter } from 'next/router';
import { useEffect, useState } from 'react';
import { useCart } from '../context/CartContext';
import { useEventTheme } from '../context/EventThemeContext';

/** Decodes a JWT payload client-side (no signature verification). */
function decodeJwt(token: string): Record<string, any> | null {
  try {
    const base64 = token.split('.')[1].replace(/-/g, '+').replace(/_/g, '/');
    return JSON.parse(atob(base64));
  } catch {
    return null;
  }
}

const Navbar = () => {
  const [theme, setTheme] = useState<'light' | 'dark'>('dark');
  const [isAuthenticated, setIsAuthenticated] = useState(false);
  const [isAdmin, setIsAdmin] = useState(false);
  const [isMobileMenuOpen, setIsMobileMenuOpen] = useState(false);
  const [isVisible, setIsVisible] = useState(true);
  const [isScrolled, setIsScrolled] = useState(false);
  const router = useRouter();
  const { cartItemsCount, openCart, isCartBouncing } = useCart();
  const { theme: siteTheme } = useEventTheme();

  useEffect(() => {
    // Force dark theme
    setTheme('dark');
    document.documentElement.setAttribute('data-theme', 'dark');
    localStorage.setItem('theme', 'dark');

    // Read auth status directly from the JWT payload — no localStorage.user needed
    const token = localStorage.getItem('token');
    if (token) {
      const payload = decodeJwt(token);
      // Treat token as expired / invalid if exp is in the past
      if (payload && !(payload.exp && Date.now() / 1000 > payload.exp)) {
        setIsAuthenticated(true);
        setIsAdmin(!!payload.is_staff);
      } else {
        // Token expired — clean up silently
        localStorage.removeItem('token');
        localStorage.removeItem('refresh_token');
        localStorage.removeItem('user');
      }
    } else {
      setIsAuthenticated(false);
      setIsAdmin(false);
    }
    setIsMobileMenuOpen(false);
  }, [router.pathname]);

  useEffect(() => {
    const handleScroll = () => {
      const scrollY = window.scrollY;
      setIsScrolled(scrollY > 20);

      if (isMobileMenuOpen) {
        setIsVisible(true);
        return;
      }

      // Hide navbar when scroll goes past the first section (e.g. 100vh on home page, 300px on other pages)
      const threshold = router.pathname === '/' ? window.innerHeight - 80 : 300;
      if (scrollY > threshold) {
        setIsVisible(false);
      } else {
        setIsVisible(true);
      }
    };

    window.addEventListener('scroll', handleScroll);
    handleScroll();

    return () => {
      window.removeEventListener('scroll', handleScroll);
    };
  }, [router.pathname, isMobileMenuOpen]);

  const toggleTheme = () => {
    const newTheme = theme === 'light' ? 'dark' : 'light';
    setTheme(newTheme);
    localStorage.setItem('theme', newTheme);
    document.documentElement.setAttribute('data-theme', newTheme);
  };

  const handleLogout = () => {
    localStorage.removeItem('token');
    localStorage.removeItem('refresh_token');
    localStorage.removeItem('user');
    setIsAuthenticated(false);
    setIsAdmin(false);
    router.push('/login');
  };

  // Public navigation links — Designer is intentionally excluded (admin-only)
  const navLinks = [
    { name: 'Inicio', href: '/' },
    { name: 'Accesos', href: '/comprar-boletos' },
    { name: 'Galería', href: '/galeria' },
    { name: 'Música', href: '/musica' },
    // { name: 'Tienda', href: '/tienda' },
    { name: 'Rastreo', href: '/rastreo' },
    { name: 'Ambar te escribe', href: '/ambar-te-escribe' },
    { name: 'Contacto', href: '/contacto' },
  ];

  return (
    <nav
      className={`fixed top-0 left-0 right-0 w-full z-[100] transition-all duration-500 ease-in-out ${isScrolled || isMobileMenuOpen
        ? 'border-b border-white/10 backdrop-blur-md shadow-lg shadow-black/30'
        : 'border-b border-transparent bg-transparent'
        }`}
      style={{
        backgroundColor: (isScrolled || isMobileMenuOpen) ? 'var(--card-bg, rgba(8, 12, 10, 0.9))' : 'transparent',
        borderColor: (isScrolled || isMobileMenuOpen) ? 'var(--border-color, rgba(229, 169, 59, 0.2))' : 'transparent',
        transform: isVisible ? 'translateY(0)' : 'translateY(-100%)',
        opacity: isVisible ? 1 : 0,
        pointerEvents: isVisible ? 'auto' : 'none',
      }}
    >
      <div className="max-w-[1200px] mx-auto px-6 md:px-8 py-5 flex items-center justify-between gap-4 w-full">
        {/* Aislamiento del Logotipo contra compresión y colapso de viewport */}
        <Link href="/" className="shrink-0 relative min-w-[120px] flex items-center gap-3 md:gap-4 group">
          <div className="w-10 h-10 shrink-0 bg-amber-honey/10 border border-amber-honey/20 rounded-full flex items-center justify-center shadow-lg shadow-amber-honey/20 transition-all duration-300 group-hover:rotate-12 overflow-hidden p-1.5 animate-pulse">
            <img src="/logos/ms_ambar_monograma_b.png" alt="Ms Ambar" className="w-full h-full object-contain shrink-0" />
          </div>
          <img src={siteTheme.logoUrl || "/logos/ms_ambar_logo_b.png"} alt="Ms Ambar" className="h-6 w-auto shrink-0 object-contain hover:opacity-85 transition-opacity" />
        </Link>

        {/* Desktop Menu */}
        <div className="hidden md:flex gap-4 lg:gap-6 items-center min-w-0 shrink">
          {navLinks.map((link) => (
            <Link
              key={link.name}
              href={link.href}
              className={`text-[10px] uppercase font-bold tracking-[0.3em] transition-all hover:text-amber-honey whitespace-nowrap shrink-0 ${router.pathname === link.href ? 'text-amber-honey' : 'opacity-60'
                }`}
            >
              {link.name}
            </Link>
          ))}

          {/* Cart Trigger Button Desktop */}
          <motion.button
            id="navbar-cart-icon"
            onClick={openCart}
            animate={
              isCartBouncing
                ? {
                  scale: [1, 1.35, 0.9, 1.15, 1],
                  rotate: [0, -10, 10, -5, 0],
                }
                : { scale: 1, rotate: 0 }
            }
            transition={{ duration: 0.5, ease: 'easeInOut' }}
            whileHover={{ scale: 1.08 }}
            whileTap={{ scale: 0.92 }}
            className={`shrink-0 relative p-2.5 rounded-full border transition-all flex items-center justify-center ${cartItemsCount > 0
                ? 'bg-amber-honey/15 border-amber-honey text-amber-honey shadow-lg shadow-amber-honey/20'
                : 'bg-[#181028] border-purple-500/30 text-purple-200 hover:text-white hover:bg-purple-600/30 hover:border-purple-400/50'
              }`}
            title="Ver Bolsa de Compras"
            aria-label="Ver Bolsa de Compras"
          >
            <ShoppingBag size={17} className="stroke-[2.2]" />
            {cartItemsCount > 0 && (
              <motion.span
                initial={{ scale: 0 }}
                animate={{ scale: 1 }}
                className="absolute -top-1.5 -right-1.5 min-w-[19px] h-[19px] px-1 bg-gradient-to-r from-amber-400 to-amber-500 text-nature-night text-[9px] font-black rounded-full flex items-center justify-center border border-amber-200 shadow-md shadow-amber-500/40"
              >
                {cartItemsCount}
              </motion.span>
            )}
          </motion.button>

          <div className="h-6 w-px bg-white/10 mx-1 shrink-0" />

          {/* Dynamic Authentication Controls (Encapsulado en sub-contenedor shrink-0) */}
          {isAuthenticated ? (
            <div className="shrink-0 flex items-center gap-2 lg:gap-3">
              {isAdmin && (
                <>
                  {/* Nectar Studio Designer — admins only */}
                  <Link
                    href="/designer"
                    className={`shrink-0 text-[9px] uppercase font-black tracking-widest flex items-center gap-1.5 px-3 py-1.5 rounded-full border transition-all ${router.pathname === '/designer'
                      ? 'bg-purple-600 text-white border-purple-400 shadow-md shadow-purple-600/40'
                      : 'text-purple-200 bg-[#1e1338] border-purple-500/30 hover:bg-purple-600/30 hover:text-white hover:border-purple-400'
                      }`}
                    title="Nectar Studio Designer — Solo Admins"
                  >
                    <Layers size={10} /> Studio
                  </Link>
                  {/* Ticket Scanner — staff only */}
                  <Link
                    href="/dashboard/scan-tickets"
                    className={`shrink-0 text-[9px] uppercase font-black tracking-widest flex items-center gap-1.5 px-3 py-1.5 rounded-full border transition-all ${router.pathname === '/dashboard/scan-tickets'
                      ? 'bg-purple-600 text-white border-purple-400 shadow-md shadow-purple-600/40'
                      : 'text-purple-200 bg-[#1e1338] border-purple-500/30 hover:bg-purple-600/30 hover:text-white hover:border-purple-400'
                      }`}
                    title="Escáner de Boletos"
                  >
                    <Camera size={10} /> Escáner
                  </Link>
                  {/* Admin Dashboard */}
                  <Link
                    href="/dashboard"
                    className={`shrink-0 text-[9px] uppercase font-black tracking-widest flex items-center gap-1.5 px-3 py-1.5 rounded-full border transition-all ${router.pathname.startsWith('/dashboard') && router.pathname !== '/dashboard/scan-tickets'
                      ? 'bg-purple-600 text-white border-purple-400 shadow-md shadow-purple-600/40'
                      : 'text-purple-200 bg-[#1e1338] border-purple-500/30 hover:bg-purple-600/30 hover:text-white hover:border-purple-400'
                      }`}
                  >
                    <Shield size={10} /> Admin
                  </Link>
                </>
              )}
              <button
                onClick={handleLogout}
                className="shrink-0 text-[9px] uppercase font-black tracking-widest opacity-60 hover:opacity-100 hover:text-red-400 transition-colors flex items-center gap-1"
                title="Cerrar Sesión"
              >
                <LogOut size={12} /> Salir
              </button>
            </div>
          ) : (
            <Link
              href="/login"
              className="shrink-0 text-[9px] uppercase font-black tracking-widest text-purple-200 hover:text-white transition-all bg-[#1e1338] border border-purple-500/40 px-4 py-2 rounded-full hover:bg-purple-600/30 hover:border-purple-400 shadow-sm"
            >
              Login
            </Link>
          )}
        </div>

        {/* Mobile controls */}
        <div className="flex md:hidden items-center gap-3 shrink-0">
          {/* Mobile Cart Trigger */}
          <motion.button
            id="mobile-navbar-cart-icon"
            onClick={openCart}
            animate={
              isCartBouncing
                ? {
                  scale: [1, 1.35, 0.9, 1.15, 1],
                  rotate: [0, -10, 10, -5, 0],
                }
                : { scale: 1, rotate: 0 }
            }
            transition={{ duration: 0.5, ease: 'easeInOut' }}
            whileTap={{ scale: 0.9 }}
            className={`relative p-2 rounded-full border transition-all flex items-center justify-center ${cartItemsCount > 0
                ? 'bg-amber-honey/15 border-amber-honey text-amber-honey shadow-md shadow-amber-honey/20'
                : 'bg-[#181028] border-purple-500/30 text-purple-200 hover:text-white'
              }`}
            aria-label="Bolsa de compras"
          >
            <ShoppingBag size={18} />
            {cartItemsCount > 0 && (
              <span className="absolute -top-1 -right-1 min-w-[17px] h-[17px] px-0.5 bg-gradient-to-r from-amber-400 to-amber-500 text-nature-night text-[8px] font-black rounded-full flex items-center justify-center border border-amber-200">
                {cartItemsCount}
              </span>
            )}
          </motion.button>

          <button
            onClick={() => setIsMobileMenuOpen(!isMobileMenuOpen)}
            className="text-white hover:text-amber-honey p-1 transition-colors outline-none"
            aria-label="Toggle menu"
          >
            {isMobileMenuOpen ? <X size={24} /> : <Menu size={24} />}
          </button>
        </div>
      </div>

      {/* Mobile Drawer */}
      <AnimatePresence>
        {isMobileMenuOpen && (
          <motion.div
            initial={{ opacity: 0, y: -20 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -20 }}
            transition={{ duration: 0.2 }}
            className="w-full bg-[#080C0A]/95 backdrop-blur-xl border-t border-white/5 p-6 flex flex-col gap-4 md:hidden absolute top-full left-0 right-0 shadow-2xl"
          >
            <div className="flex flex-col gap-3">
              {navLinks.map((link) => (
                <Link
                  key={link.name}
                  href={link.href}
                  className={`text-[11px] uppercase font-bold tracking-[0.25em] transition-all hover:text-amber-honey py-2 border-b border-white/[0.03] ${router.pathname === link.href ? 'text-amber-honey' : 'opacity-60'
                    }`}
                >
                  {link.name}
                </Link>
              ))}
            </div>

            {/* Authentication state in mobile menu */}
            {isAuthenticated ? (
              <div className="flex flex-col gap-3 pt-3 border-t border-white/10">
                {isAdmin && (
                  <div className="flex flex-col gap-2 w-full mb-1">
                    <div className="flex gap-3">
                      <Link
                        href="/designer"
                        className={`text-[10px] uppercase font-black tracking-widest flex items-center justify-center gap-1.5 px-4 py-2.5 rounded-full border transition-all flex-1 ${router.pathname === '/designer'
                          ? 'bg-purple-600 text-white border-purple-400 shadow-md'
                          : 'text-purple-200 bg-[#1e1338] border-purple-500/30 hover:bg-purple-600/30 hover:text-white'
                          }`}
                      >
                        <Layers size={12} /> Studio
                      </Link>
                      <Link
                        href="/dashboard"
                        className={`text-[10px] uppercase font-black tracking-widest flex items-center justify-center gap-1.5 px-4 py-2.5 rounded-full border transition-all flex-1 ${router.pathname.startsWith('/dashboard') && router.pathname !== '/dashboard/scan-tickets'
                          ? 'bg-purple-600 text-white border-purple-400 shadow-md'
                          : 'text-purple-200 bg-[#1e1338] border-purple-500/30 hover:bg-purple-600/30 hover:text-white'
                          }`}
                      >
                        <Shield size={12} /> Admin
                      </Link>
                    </div>
                    <Link
                      href="/dashboard/scan-tickets"
                      className={`text-[10px] uppercase font-black tracking-widest flex items-center justify-center gap-1.5 px-4 py-2.5 rounded-full border transition-all w-full ${router.pathname === '/dashboard/scan-tickets'
                        ? 'bg-purple-600 text-white border-purple-400 shadow-md'
                        : 'text-purple-200 bg-[#1e1338] border-purple-500/30 hover:bg-purple-600/30 hover:text-white'
                        }`}
                    >
                      <Camera size={12} /> Escáner de Boletos
                    </Link>
                  </div>
                )}
                <button
                  onClick={handleLogout}
                  className="text-[10px] uppercase font-black tracking-widest text-red-400 hover:text-red-300 transition-colors flex items-center justify-center gap-1.5 py-3 bg-red-500/10 border border-red-500/20 rounded-2xl w-full"
                >
                  <LogOut size={14} /> Salir
                </button>
              </div>
            ) : (
              <Link
                href="/login"
                className="text-[10px] uppercase font-black tracking-widest text-purple-200 hover:text-white text-center transition-all bg-[#1e1338] border border-purple-500/40 py-3 rounded-2xl hover:bg-purple-600/30 hover:border-purple-400 mt-2 shadow-sm"
              >
                Login
              </Link>
            )}
          </motion.div>
        )}
      </AnimatePresence>
    </nav>
  );
};

export default Navbar;
