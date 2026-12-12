import { useCallback, useEffect, useState } from 'react';
import { Building2, LogOut, ChevronDown, CheckCircle2, AlertCircle, X } from 'lucide-react';
import { apiGet, setUnauthorizedHandler } from './api';
import { getToken, leerSesion, limpiarSesion, msHastaExpirar } from './sesion';
import Auth from './pantallas/0Auth';
import Descubrir from './pantallas/1Descubrir';
import CrearComunidad from './pantallas/2CrearComunidad';
import Comunidad from './pantallas/3Comunidad';
import Orden from './pantallas/4Orden';
import Compra from './pantallas/5Compra';

const MENSAJE_SESION_EXPIRADA = 'Tu sesión expiró. Inicia sesión nuevamente.';
const MAX_TIMEOUT = 2 ** 31 - 1;

// Resultado del pago que el gateway deja en la URL al volver de Webpay: /?pago=<resultado>&pedido=<id>.
const AVISOS_PAGO = {
  aprobado: { ok: true, texto: '¡Pago aprobado! Tu participación quedó pagada.' },
  rechazado: { ok: false, texto: 'El pago fue rechazado por el medio de pago. Puedes intentarlo de nuevo mientras tus unidades sigan apartadas.' },
  cancelado: { ok: false, texto: 'Cancelaste el pago en Webpay. Tus unidades siguen apartadas por unos minutos si quieres reintentar.' },
  expirado: { ok: false, texto: 'Se agotó el tiempo para pagar. Revisa el estado de tu participación e inténtalo de nuevo.' },
  error: { ok: false, texto: 'No pudimos confirmar el pago. Revisa el estado de tu participación antes de volver a pagar.' },
};

function leerRetornoPago() {
  const params = new URLSearchParams(window.location.search);
  const pago = params.get('pago');
  if (!AVISOS_PAGO[pago]) return null;
  return { pago, pedido: params.get('pedido') };
}

export default function App() {
  const [usuario, setUsuario] = useState(() => leerSesion()?.user ?? null);
  const [avisoLogin, setAvisoLogin] = useState('');
  const [pantalla, setPantalla] = useState('descubrir');
  const [menuPerfilAbierto, setMenuPerfilAbierto] = useState(false);

  const [comunidadActiva, setComunidadActiva] = useState(null);
  const [pedidoActivo, setPedidoActivo] = useState(null);

  const [retornoPago] = useState(leerRetornoPago);
  const [avisoPago, setAvisoPago] = useState(() => (retornoPago ? AVISOS_PAGO[retornoPago.pago] : null));

  // La URL de retorno de Webpay se limpia de inmediato: el estado real se consulta a la API, no al parámetro.
  useEffect(() => {
    if (window.location.search) window.history.replaceState(null, '', window.location.pathname);
  }, []);

  const cerrarSesion = useCallback((motivo = '') => {
    limpiarSesion();
    setUsuario(null);
    setAvisoLogin(motivo);
    setAvisoPago(null);
    setMenuPerfilAbierto(false);
    setComunidadActiva(null);
    setPedidoActivo(null);
    setPantalla('descubrir');
  }, []);

  // Un 401 de la API (token vencido o inválido) lleva al login.
  useEffect(() => {
    setUnauthorizedHandler(() => cerrarSesion(MENSAJE_SESION_EXPIRADA));
    return () => setUnauthorizedHandler(null);
  }, [cerrarSesion]);

  // El token dura 30 minutos y no se renueva: se cierra la sesión justo cuando vence.
  useEffect(() => {
    if (!usuario) return undefined;
    const restante = msHastaExpirar(getToken());
    if (!Number.isFinite(restante)) return undefined;
    const temporizador = setTimeout(() => cerrarSesion(MENSAJE_SESION_EXPIRADA), Math.min(restante, MAX_TIMEOUT));
    return () => clearTimeout(temporizador);
  }, [usuario, cerrarSesion]);

  // Al volver de Webpay se abre directamente el pedido que se pagó.
  useEffect(() => {
    if (!usuario || !retornoPago?.pedido) return undefined;
    let activo = true;
    (async () => {
      try {
        const pedido = await apiGet(`/orders/${retornoPago.pedido}`);
        const comunidad = await apiGet(`/communities/${pedido.community_id}`);
        if (!activo) return;
        setComunidadActiva(comunidad);
        setPedidoActivo(pedido);
        setPantalla('compra');
      } catch {
        // Si no se puede abrir el pedido, la persona se queda en el inicio con el aviso del pago.
      }
    })();
    return () => {
      activo = false;
    };
  }, [usuario, retornoPago]);

  function manejarAutenticado(datosUsuario) {
    setUsuario(datosUsuario);
    setAvisoLogin('');
    setPantalla('descubrir');
  }

  if (!usuario) {
    return <Auth onAutenticado={manejarAutenticado} aviso={avisoLogin} />;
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
              <div className="w-7 h-7 rounded-full bg-[#E1E2FA] text-[#191F8A] font-bold text-xs flex items-center justify-center">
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
                  className="w-full px-4 py-2.5 text-left text-xs text-stone-700 hover:bg-[#E1E2FA]/50 hover:text-[#191F8A] flex items-center gap-2.5 font-medium transition-colors cursor-pointer"
                >
                  <Building2 className="w-4 h-4 text-[#191F8A]" />
                  Solicitar crear nueva comunidad
                </button>

                <button
                  type="button"
                  onClick={() => cerrarSesion()}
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
        {avisoPago && (
          <div
            role="status"
            className={`mb-6 flex items-start gap-3 rounded-2xl border p-4 text-sm ${
              avisoPago.ok ? 'bg-green-50 border-green-200 text-green-900' : 'bg-amber-50 border-amber-200 text-amber-900'
            }`}
          >
            {avisoPago.ok ? <CheckCircle2 className="w-5 h-5 shrink-0 text-green-600" /> : <AlertCircle className="w-5 h-5 shrink-0 text-amber-600" />}
            <p className="flex-1">{avisoPago.texto}</p>
            <button type="button" onClick={() => setAvisoPago(null)} title="Cerrar aviso" className="p-1 rounded-full hover:bg-black/5 cursor-pointer">
              <X className="w-4 h-4" />
            </button>
          </div>
        )}

        {pantalla === 'descubrir' && (
          <Descubrir
            usuario={usuario}
            onCrearComunidad={() => setPantalla('crear-comunidad')}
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
    </div>
  );
}