import { useEffect, useState } from 'react';
import { MapPin, ShoppingBag, Building2, Copy, Check, Plus, UserPlus } from 'lucide-react';
import { apiGet } from '../api';

export default function Descubrir({ usuario, onVerComunidad, onCrearComunidad }) {
  // GET /me/overview: perfil + comunidades de la persona en una sola llamada.
  // Si el servicio de comunidades falla, el gateway igual responde con `communities: null` y `degraded`.
  const [estado, setEstado] = useState({ cargando: true, comunidades: [], degradado: false, error: '' });
  const [intento, setIntento] = useState(0);
  const [copiado, setCopiado] = useState(false);

  useEffect(() => {
    let activo = true;
    apiGet('/me/overview')
      .then((resumen) => {
        if (!activo) return;
        setEstado({
          cargando: false,
          comunidades: resumen.communities ?? [],
          degradado: (resumen.degraded || []).includes('community') || resumen.communities == null,
          error: '',
        });
      })
      .catch((e) => {
        if (activo) setEstado({ cargando: false, comunidades: [], degradado: false, error: e.message });
      });
    return () => {
      activo = false;
    };
  }, [intento]);

  function reintentar() {
    setEstado((actual) => ({ ...actual, cargando: true, error: '' }));
    setIntento((n) => n + 1);
  }

  function copiarId() {
    navigator.clipboard?.writeText(usuario.id);
    setCopiado(true);
    setTimeout(() => setCopiado(false), 2000);
  }

  const { cargando, comunidades, degradado, error } = estado;

  return (
    <div className="space-y-8">
      <div className="bg-white rounded-3xl p-6 md:p-8 border border-stone-200/80 shadow-sm space-y-5">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-3">
          <div className="space-y-2 max-w-2xl">
            <h1 className="font-serif text-2xl sm:text-3xl font-bold leading-tight text-stone-900">
              Compra junto a tu comunidad
            </h1>
            <p className="text-xs sm:text-sm text-stone-600">
              Las comunidades son cerradas: el administrador de tu edificio o barrio te incorpora con tu ID de usuario.
              Compártelo con él y, cuando te agregue, la comunidad aparecerá aquí abajo.
            </p>
          </div>
          <div className="flex items-center gap-1 text-xs text-stone-500 shrink-0">
            <MapPin className="w-4 h-4 text-[#535BE0]" />
            <span>Gran <strong>Concepción</strong></span>
          </div>
        </div>

        <div className="flex flex-col sm:flex-row gap-3">
          <div className="relative flex-1">
            <input
              readOnly
              value={usuario.id}
              aria-label="Tu ID de usuario"
              onFocus={(e) => e.target.select()}
              className="w-full bg-stone-50 border border-stone-200 rounded-xl py-3 pl-10 pr-4 text-xs sm:text-sm font-mono text-stone-700 focus:outline-none focus:ring-2 focus:ring-[#535BE0]"
            />
            <UserPlus className="w-4 h-4 text-stone-400 absolute left-3.5 top-3.5" />
          </div>
          <div className="flex gap-2">
            <button
              type="button"
              onClick={copiarId}
              className="flex-1 sm:flex-initial bg-[#535BE0] hover:bg-[#191F8A] text-white text-xs font-semibold px-6 py-3 rounded-full flex items-center justify-center gap-2 transition-colors cursor-pointer whitespace-nowrap"
            >
              {copiado ? <Check className="w-4 h-4" /> : <Copy className="w-4 h-4" />}
              {copiado ? 'ID copiado' : 'Copiar mi ID'}
            </button>
            <button
              type="button"
              onClick={onCrearComunidad}
              className="bg-[#E1E2FA] hover:bg-[#B8BDD9] text-[#535BE0] text-xs font-bold px-4 py-3 rounded-full flex items-center justify-center gap-2 transition-colors cursor-pointer whitespace-nowrap"
            >
              <Plus className="w-4 h-4" />
              <span>Crear comunidad</span>
            </button>
          </div>
        </div>
      </div>

      <div className="space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="font-serif font-bold text-xl text-stone-900">Mis comunidades</h2>
          {!degradado && !error && <span className="text-xs font-bold text-[#535BE0]">{comunidades.length} activas</span>}
        </div>

        {cargando && <p className="text-sm text-stone-500">Cargando tus comunidades…</p>}

        {error && (
          <div className="text-sm text-red-700 bg-red-50 border border-red-200 rounded-xl p-3 flex flex-wrap items-center justify-between gap-3">
            <span>No se pudieron cargar tus comunidades: {error}</span>
            <button type="button" onClick={reintentar} className="text-xs font-bold underline cursor-pointer">Reintentar</button>
          </div>
        )}

        {!cargando && degradado && (
          <div className="text-sm text-amber-900 bg-amber-50 border border-amber-200 rounded-xl p-3 flex flex-wrap items-center justify-between gap-3">
            <span>Tu cuenta cargó bien, pero las comunidades no están disponibles en este momento.</span>
            <button type="button" onClick={reintentar} className="text-xs font-bold underline cursor-pointer">Reintentar</button>
          </div>
        )}

        {!cargando && !error && !degradado && comunidades.length === 0 && (
          <div className="bg-white rounded-2xl border border-stone-200/80 p-8 text-center space-y-2">
            <p className="font-serif font-bold text-lg text-stone-800">Aún no perteneces a ninguna comunidad</p>
            <p className="text-xs text-stone-500 max-w-md mx-auto">
              Pásale tu ID al administrador de tu edificio para que te incorpore, o crea tu propia comunidad.
            </p>
          </div>
        )}

        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
          {comunidades.map((comunidad) => (
            <div
              key={comunidad.id}
              className="bg-white rounded-2xl overflow-hidden border border-stone-200/80 shadow-sm hover:shadow-md transition-shadow flex flex-col justify-between"
            >
              <div>
                <div className="h-28 bg-[#E1E2FA] flex items-center justify-center">
                  <Building2 className="w-10 h-10 text-[#535BE0]/50" />
                </div>
                <div className="p-5 space-y-2">
                  <h3 className="font-serif font-bold text-xl text-stone-900">{comunidad.name}</h3>
                  <p className="text-xs text-stone-600 leading-relaxed pt-1">
                    {comunidad.description || 'Juntamos pedidos comunitarios para comprar al por mayor y reducir el precio por unidad.'}
                  </p>
                  <p className="text-xs text-stone-500 flex items-center gap-1 pt-1">
                    <MapPin className="w-3.5 h-3.5 shrink-0" />
                    {comunidad.location}
                  </p>
                </div>
              </div>
              <div className="p-5 pt-0">
                <button
                  type="button"
                  onClick={() => onVerComunidad(comunidad)}
                  className="w-full bg-[#535BE0] hover:bg-[#191F8A] text-white text-xs font-semibold py-3 rounded-full flex items-center justify-center gap-2 transition-colors cursor-pointer"
                >
                  <ShoppingBag className="w-4 h-4" />
                  Entrar / Ver compras activas
                </button>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
