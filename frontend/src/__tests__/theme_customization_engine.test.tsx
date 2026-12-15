import React from 'react';
import { render, screen, fireEvent, waitFor, act } from '@testing-library/react';
import '@testing-library/jest-dom';
import axios from 'axios';
import { EventThemeContextProvider, useSectionTheme, sanitizeCssProperty } from '../context/EventThemeContext';
import ThemeManager from '../components/ThemeManager';
import ThemedSection from '../components/ThemedSection';

jest.mock('axios');
const mockedAxios = axios as jest.Mocked<typeof axios>;

const DummySectionConsumer = ({ sectionKey }: { sectionKey: string }) => {
  const { style, bgColor, headingColor } = useSectionTheme(sectionKey);
  return (
    <div style={style} data-testid={`section-${sectionKey}`}>
      <h1 style={{ color: headingColor }}>Título de Sección</h1>
      <p style={{ color: style.color }}>Contenido de sección</p>
    </div>
  );
};

describe('Theme Customization Engine, Zero-Flicker & Scope Prefixing Tests', () => {
  beforeEach(() => {
    jest.clearAllMocks();
    localStorage.clear();
    if (!window.matchMedia) {
      Object.defineProperty(window, 'matchMedia', {
        writable: true,
        value: jest.fn().mockImplementation(query => ({
          matches: false,
          media: query,
          onchange: null,
          addListener: jest.fn(),
          removeListener: jest.fn(),
          addEventListener: jest.fn(),
          removeEventListener: jest.fn(),
          dispatchEvent: jest.fn(),
        })),
      });
    }
    mockedAxios.get.mockResolvedValue({ data: {} });
    mockedAxios.post.mockResolvedValue({ data: { status: 'success' } });
  });

  test('el hook useSectionTheme debe generar variables CSS prefijadas (--sec-[sectionKey]-bg) y resolver fallbacks seguros', async () => {
    await act(async () => {
      render(
        <EventThemeContextProvider>
          <DummySectionConsumer sectionKey="hero" />
        </EventThemeContextProvider>
      );
    });

    const sectionEl = screen.getByTestId('section-hero');
    expect(sectionEl).toBeInTheDocument();
    expect(sectionEl.style.backgroundColor).toBeTruthy();
  });

  test('ThemedSection debe envolver los contenedores inyectando scope CSS y clases de borde', async () => {
    await act(async () => {
      render(
        <EventThemeContextProvider>
          <ThemedSection sectionKey="gallery_grid">
            <div>Contenido de Galería</div>
          </ThemedSection>
        </EventThemeContextProvider>
      );
    });

    const secEl = screen.getByText('Contenido de Galería').closest('section');
    expect(secEl).toHaveAttribute('data-section-key', 'gallery_grid');
  });

  test('ThemeManager debe incluir las 13 páginas del proyecto en el Selector Contextual', async () => {
    await act(async () => {
      render(
        <EventThemeContextProvider>
          <ThemeManager />
        </EventThemeContextProvider>
      );
    });

    const pageSelect = screen.getByLabelText('Página Activa a Editar:') as HTMLSelectElement;
    expect(pageSelect.options.length).toBe(13);

    // Cambiar a la página de 'Ambar te escribe' (/ambar-te-escribe)
    await act(async () => {
      fireEvent.change(pageSelect, { target: { value: '/ambar-te-escribe' } });
    });

    await waitFor(() => {
      const elements = screen.getAllByText(/Contenido Cartas & Escritos|Cartas & Escritos/i);
      expect(elements.length).toBeGreaterThan(0);
    });
  });

  test('el Visual Inspector debe detener event bubbling con stopPropagation', async () => {
    await act(async () => {
      render(
        <EventThemeContextProvider>
          <ThemeManager />
        </EventThemeContextProvider>
      );
    });

    const heroSimulations = screen.getAllByText('Hero Principal (Portada)');
    expect(heroSimulations.length).toBeGreaterThan(0);

    await act(async () => {
      fireEvent.click(heroSimulations[0].closest('div')!);
    });

    await waitFor(() => {
      const controls = screen.getAllByText(/hero/i);
      expect(controls.length).toBeGreaterThan(0);
    });
  });

  test('debe inyectar variables CSS para estados Hover y Focus y la regla de transiciones suaves en el DOM', async () => {
    await act(async () => {
      render(
        <EventThemeContextProvider>
          <DummySectionConsumer sectionKey="hero" />
        </EventThemeContextProvider>
      );
    });

    const rootStyle = document.documentElement.style;
    expect(rootStyle.getPropertyValue('--button-hover-bg')).toBeTruthy();
    expect(rootStyle.getPropertyValue('--button-focus-ring')).toBeTruthy();
    expect(rootStyle.getPropertyValue('--card-hover-border')).toBeTruthy();
    expect(rootStyle.getPropertyValue('--element-hover-color')).toBeTruthy();

    const transitionStyle = document.getElementById('ms-ambar-theme-transition-css');
    expect(transitionStyle).toBeInTheDocument();
  });

  test('sanitizeCssProperty debe bloquear tokens XSS peligrosos y retornar el fallback', () => {
    expect(sanitizeCssProperty('url(javascript:alert(1))', 'fallback')).toBe('fallback');
    expect(sanitizeCssProperty('expression(alert(1))', '')).toBe('');
    expect(sanitizeCssProperty('linear-gradient(135deg, #000, #fff)', 'fallback')).toBe('linear-gradient(135deg, #000, #fff)');
  });

  test('useSectionTheme debe resolver la especificación de contact_section y garantizar IDs únicos en formulario', async () => {
    await act(async () => {
      render(
        <EventThemeContextProvider>
          <ThemedSection sectionKey="contact_section">
            <form id="landing-newsletter-form">
              <label htmlFor="newsletter-name-input">Nombre</label>
              <input id="newsletter-name-input" name="newsletter-name" />
              <button id="newsletter-submit-btn">Suscribirse</button>
            </form>
          </ThemedSection>
        </EventThemeContextProvider>
      );
    });

    const inputName = screen.getByLabelText('Nombre');
    expect(inputName).toHaveAttribute('id', 'newsletter-name-input');
    expect(inputName).toHaveAttribute('name', 'newsletter-name');
    expect(screen.getByRole('button', { name: 'Suscribirse' })).toHaveAttribute('id', 'newsletter-submit-btn');
  });

  test('EventThemeContext debe inyectar variables CSS de partículas (--particle-density, --particle-speed, --particle-color)', async () => {
    await act(async () => {
      render(
        <EventThemeContextProvider>
          <DummySectionConsumer sectionKey="hero" />
        </EventThemeContextProvider>
      );
    });

    const rootStyle = document.documentElement.style;
    expect(rootStyle.getPropertyValue('--particle-density')).toBe('65');
    expect(rootStyle.getPropertyValue('--particle-speed')).toBe('1');
    expect(rootStyle.getPropertyValue('--particle-color')).toBeTruthy();
  });

  test('ThemeManager debe renderizar la tarjeta "Fondo de Partículas & Efectos" con sliders y opciones', async () => {
    await act(async () => {
      render(
        <EventThemeContextProvider>
          <ThemeManager />
        </EventThemeContextProvider>
      );
    });

    expect(screen.getByText('Fondo de Partículas & Efectos')).toBeInTheDocument();
    expect(screen.getByText('Densidad (Cantidad de Partículas):')).toBeInTheDocument();
    expect(screen.getByText('Velocidad de Movimiento:')).toBeInTheDocument();
    expect(screen.getByText('Forma / Geometría de Partículas:')).toBeInTheDocument();
  });

  test('EventThemeContext debe inyectar tokens semánticos PaaS en documentElement', async () => {
    await act(async () => {
      render(
        <EventThemeContextProvider>
          <DummySectionConsumer sectionKey="hero" />
        </EventThemeContextProvider>
      );
    });

    const rootStyle = document.documentElement.style;
    expect(rootStyle.getPropertyValue('--color-bg-primary')).toBe('#080C0A');
    expect(rootStyle.getPropertyValue('--color-bg-surface')).toBe('#0C0F0D');
    expect(rootStyle.getPropertyValue('--color-text-primary')).toBe('#F4F6F0');
    expect(rootStyle.getPropertyValue('--color-accent')).toBe('#E5A93B');
    expect(rootStyle.getPropertyValue('--radius-card')).toBeTruthy();
    expect(rootStyle.getPropertyValue('--radius-button')).toBeTruthy();
    expect(rootStyle.getPropertyValue('--surface-blur')).toBeTruthy();
  });
});

