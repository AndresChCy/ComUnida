import { useState } from 'react';
import { Building2, LogOut, ChevronDown } from 'lucide-react';
import { DEMO_USER_ID } from './api';
import { clearCurrentUserId } from './sesion';
import Auth from './pantallas/0Auth';
import Descubrir from './pantallas/1Descubrir';
import CrearComunidad from './pantallas/2CrearComunidad';
import Comunidad from './pantallas/3Comunidad';
import Orden from './pantallas/4Orden';
import Compra from './pantallas/5Compra';

const COMUNIDAD_EJEMPLO = {
  id: 'demo-comunidad-1',
  name: 'Edificio Pedro de Valdivia',
  location: 'Concepción',
  invite_code: 'CONCE-482',
  description: 'Compra colectiva de abarrotes y artículos de hogar para residentes.',
};

const PEDIDO_EJEMPLO = {
  id: 'demo-pedido-1',
  title: 'Despensa Mensual Mayorista',
  status: 'OPEN',
  goal_amount: 20,
  unit: 'UNIT',
  items: [],
};

function leerUsuarioGuardado() {
  try {
    return JSON.parse(localStorage.getItem('comunida_user') || 'null');
  } catch {
    return null;
  }
}

export default function App() {
  const [usuario, setUsuario] = useState(leerUsuarioGuardado);
  const [pantalla, setPantalla] = useState('descubrir');
  const [menuPerfilAbierto, setMenuPerfilAbierto] = useState(false);

  const [comunidadActiva, setComunidadActiva] = useState(null);
  const [pedidoActivo, setPedidoActivo] = useState(null);

  function manejarAutenticado(datosUsuario) {
    localStorage.setItem('comunida_user', JSON.stringify(datosUsuario));
    setUsuario(datosUsuario);
    setPantalla('descubrir');
  }

  function manejarCerrarSesion() {
    clearCurrentUserId();
    localStorage.removeItem('comunida_user');
    setUsuario(null);
    setMenuPerfilAbierto(false);
    setComunidadActiva(null);
    setPedidoActivo(null);
    setPantalla('descubrir');
  }

  function cambiarVistaPrevia(vista) {
    if (vista === 'auth') {
      manejarCerrarSesion();
      return;
    }
    if (!usuario) {
      const demo = { id: DEMO_USER_ID, nombre: 'Usuario de prueba', email: 'demo@comunida.cl' };
      localStorage.setItem('comunida_user', JSON.stringify(demo));
      setUsuario(demo);
    }
    if (!comunidadActiva) setComunidadActiva(COMUNIDAD_EJEMPLO);
    if (!pedidoActivo) setPedidoActivo(PEDIDO_EJEMPLO);
    setPantalla(vista);
  }

  if (!usuario) {
    return (
      <>
        <Auth onAutenticado={manejarAutenticado} />
        {import.meta.env.DEV && <BarraVistaPrevia actual="auth" onCambiar={cambiarVistaPrevia} />}
      </>
    );
  }

  const iniciales = (usuario.nombre || usuario.email || 'US')
    .split(' ')
    .map((p) => p[0])
    .join('')
    .slice(0, 2)
    .toUpperCase();

  return (
    <div className="min-h-screen bg-[#F7F5F0] text-stone-800 flex flex-col">
      <header className="bg-white border-b border-stone-200 sticky top-0 z-40">
        <div className="max-w-5xl mx-auto px-4 sm:px-6 h-16 flex items-center justify-between">
          <button
            type="button"
            onClick={() => {
              setMenuPerfilAbierto(false);
              setPantalla('descubrir');
            }}
            className="flex items-center gap-2.5 text-left cursor-pointer"
          >
            <div className="w-9 h-9 rounded-xl bg-[#191F8A] text-white font-serif font-bold text-lg flex items-center justify-center shadow-sm">
              <svg 
              xmlns="http://w3.org" 
              viewBox="0 0 24 24" 
              fill="none" 
              stroke="currentColor" 
              strokeWidth="2" 
              strokeLinecap="round" 
              strokeLinejoin="round" 
              className="w-6 h-6"
            >
              <path d="M6 2 3 6v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2V6l-3-4Z" />
              <path d="M3 6h18" />
              <path d="M16 10a4 4 0 0 1-8 0" />
            </svg>
            </div>
            <div>
              <b><span className="font-['Timmana',sans-serif] text-xl font-bold text-[#191F8A] tracking-tight block leading-none">
                ComUnida
              </span></b>
            </div>
          </button>

          <div className="relative">
            <button
              type="button"
              onClick={() => setMenuPerfilAbierto((prev) => !prev)}
              className="flex items-center gap-2 bg-stone-50 hover:bg-stone-100 border border-stone-200 rounded-full pl-1.5 pr-3 py-1 transition-colors cursor-pointer"
            >
              <div className="w-7 h-7 rounded-full bg-[#E1EFE6] text-[#191F8A] font-bold text-xs flex items-center justify-center">
                {iniciales}
              </div>
              <span className="text-xs font-medium text-stone-700 hidden sm:inline">
                {usuario.nombre || usuario.email}
              </span>
              <ChevronDown className="w-3.5 h-3.5 text-stone-500" />
            </button>

            {menuPerfilAbierto && (
              <div className="absolute right-0 mt-2 w-64 bg-white rounded-2xl shadow-lg border border-stone-200/90 py-2 z-50">
                <div className="px-4 py-2.5 border-b border-stone-100">
                  <p className="text-xs font-bold text-stone-900 truncate">
                    {usuario.nombre || 'Residente'}
                  </p>
                  <p className="text-[11px] text-stone-500 truncate">{usuario.email}</p>
                </div>

                <button
                  type="button"
                  onClick={() => {
                    setMenuPerfilAbierto(false);
                    setPantalla('crear-comunidad');
                  }}
                  className="w-full px-4 py-2.5 text-left text-xs text-stone-700 hover:bg-[#E1EFE6]/50 hover:text-[#191F8A] flex items-center gap-2.5 font-medium transition-colors cursor-pointer"
                >
                  <Building2 className="w-4 h-4 text-[#191F8A]" />
                  Solicitar crear nueva comunidad
                </button>

                <button
                  type="button"
                  onClick={manejarCerrarSesion}
                  className="w-full px-4 py-2.5 text-left text-xs text-red-600 hover:bg-red-50 flex items-center gap-2.5 font-medium transition-colors cursor-pointer"
                >
                  <LogOut className="w-4 h-4" />
                  Cerrar sesión
                </button>
              </div>
            )}
          </div>
        </div>
      </header>

      <main className="flex-1 max-w-5xl w-full mx-auto px-4 sm:px-6 py-6 sm:py-8">
        {pantalla === 'descubrir' && (
          <Descubrir
            onVerComunidad={(comunidad) => {
              setComunidadActiva(comunidad);
              setPantalla('comunidad');
            }}
          />
        )}

        {pantalla === 'crear-comunidad' && (
          <CrearComunidad
            onVolver={() => setPantalla('descubrir')}
            onCreada={(comunidad) => {
              setComunidadActiva(comunidad);
              setPantalla('comunidad');
            }}
          />
        )}

        {pantalla === 'comunidad' && comunidadActiva && (
          <Comunidad
            comunidad={comunidadActiva}
            onVolver={() => setPantalla('descubrir')}
            onCrearPedido={() => setPantalla('crear-pedido')}
            onVerPedido={(pedido) => {
              setPedidoActivo(pedido);
              setPantalla('compra');
            }}
          />
        )}

        {pantalla === 'crear-pedido' && comunidadActiva && (
          <Orden
            comunidad={comunidadActiva}
            onVolver={() => setPantalla('comunidad')}
            onCreado={(pedido) => {
              setPedidoActivo(pedido);
              setPantalla('compra');
            }}
          />
        )}

        {pantalla === 'compra' && pedidoActivo && (
          <Compra
            pedido={pedidoActivo}
            comunidad={comunidadActiva}
            onVolver={() => setPantalla('comunidad')}
          />
        )}
      </main>

      {import.meta.env.DEV && <BarraVistaPrevia actual={pantalla} onCambiar={cambiarVistaPrevia} />}
    </div>
  );
}

function BarraVistaPrevia({ actual, onCambiar }) {
  const vistas = [
    { id: 'auth', label: '0. Auth' },
    { id: 'descubrir', label: '1. Mis Comunidades' },
    { id: 'crear-comunidad', label: '2. Crear' },
    { id: 'comunidad', label: '3. Comunidad' },
    { id: 'crear-pedido', label: '4. Orden' },
    { id: 'compra', label: '5. Compra' },
  ];

  return (
    <div className="fixed bottom-3 right-3 z-50 bg-stone-900/95 text-white px-3 py-2 rounded-full text-[11px] flex flex-wrap items-center gap-1 shadow-lg border border-stone-700">
      <span className="text-stone-400 font-semibold px-1">Vista:</span>
      {vistas.map((v) => (
        <button
          key={v.id}
          type="button"
          onClick={() => onCambiar(v.id)}
          className={`px-2.5 py-1 rounded-full transition-colors cursor-pointer ${
            actual === v.id ? 'bg-[#191F8A] text-white font-bold' : 'text-stone-300 hover:bg-stone-800'
          }`}
        >
          {v.label}
        </button>
      ))}
    </div>
  );
}