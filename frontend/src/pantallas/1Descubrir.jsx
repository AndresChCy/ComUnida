import { useEffect, useState } from 'react';
import { MapPin, ShoppingBag, KeyRound, QrCode, Lock, Camera, X, CheckCircle2 } from 'lucide-react';
import { apiGet, apiPost } from '../api';
import { getCurrentUserId } from '../sesion';

const IMAGEN_COMUNIDAD = 'https://upload.wikimedia.org/wikipedia/commons/3/3e/Edificio_Pedro_de_Valdivia%2C_Concepci%C3%B3n.jpg?utm_source=es.wikipedia.org&utm_campaign=index&utm_content=original';

export default function Descubrir({ onVerComunidad }) {
  const currentUserId = getCurrentUserId();
  const [misComunidades, setMisComunidades] = useState([]);
  const [codigo, setCodigo] = useState('');
  const [loading, setLoading] = useState(true);
  const [joining, setJoining] = useState(false);
  const [error, setError] = useState('');
  const [joinError, setJoinError] = useState('');
  const [escanerAbierto, setEscanerAbierto] = useState(false);

  async function cargarMisComunidades() {
    setLoading(true);
    setError('');
    try {
      const todas = await apiGet('/communities/');
      const verificadas = await Promise.all(
        todas.map(async (c) => {
          try {
            const members = await apiGet(`/communities/${c.id}/members`);
            const esMiembro = members.some((m) => m.user_id === currentUserId && m.status === 'ACTIVE');
            return esMiembro ? c : null;
          } catch {
            return null;
          }
        })
      );
      setMisComunidades(verificadas.filter(Boolean));
    } catch (e) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    cargarMisComunidades();
  }, [currentUserId]);

  async function unirseConCodigo(codigoIngresado) {
    const limpio = (codigoIngresado || codigo).trim().toUpperCase();
    if (!limpio) {
      setJoinError('Ingresa el código de invitación de tu edificio o conserjería.');
      return;
    }
    setJoining(true);
    setJoinError('');
    try {
      const comunidadUnida = await apiPost('/communities/join', {
        user_id: currentUserId,
        invite_code: limpio,
      });
      setCodigo('');
      await cargarMisComunidades();
      if (comunidadUnida?.id) onVerComunidad(comunidadUnida);
    } catch (e) {
      setJoinError(e.message || 'Código de invitación inválido o expirado.');
    } finally {
      setJoining(false);
    }
  }

  return (
    <div className="space-y-8">
      <div className="bg-white rounded-3xl p-6 md:p-8 border border-stone-200/80 shadow-sm space-y-5">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-3">
          <div className="space-y-2 max-w-2xl">
            <span className="text-xs tracking-wider uppercase font-bold text-[#2D5A43] bg-[#E1EFE6] px-3 py-1 rounded-full inline-flex items-center gap-1.5">
              <Lock className="w-3.5 h-3.5" /> ACCESO PRIVADO POR INVITACIÓN
            </span>
            <h1 className="font-serif text-2xl sm:text-3xl font-bold leading-tight text-stone-900">
              Únete a tu comunidad con código o QR
            </h1>
            <p className="text-xs sm:text-sm text-stone-600">
              Por privacidad de los residentes, las comunidades no aparecen en búsquedas públicas. Ingresa el código de tu edificio o escanea el QR de conserjería.
            </p>
          </div>
          <div className="flex items-center gap-1 text-xs text-stone-500 shrink-0">
            <MapPin className="w-4 h-4 text-[#2D5A43]" />
            <span>Gran <strong>Concepción</strong></span>
          </div>
        </div>

        <div className="flex flex-col sm:flex-row gap-3">
          <div className="relative flex-1">
            <input
              type="text"
              value={codigo}
              onChange={(e) => setCodigo(e.target.value.toUpperCase())}
              placeholder="Ingresa código de invitación (ej. CONCE-482)..."
              className="w-full bg-stone-50 border border-stone-200 rounded-xl py-3 pl-10 pr-4 text-sm font-mono uppercase tracking-wider focus:outline-none focus:ring-2 focus:ring-[#2D5A43] focus:bg-white transition-all"
            />
            <KeyRound className="w-4 h-4 text-stone-400 absolute left-3.5 top-3.5" />
          </div>

          <div className="flex gap-2">
            <button
              type="button"
              disabled={joining}
              onClick={() => unirseConCodigo()}
              className="flex-1 sm:flex-initial bg-[#2D5A43] hover:bg-[#234734] disabled:bg-stone-300 text-white text-xs font-semibold px-6 py-3 rounded-full flex items-center justify-center gap-2 transition-colors cursor-pointer whitespace-nowrap"
            >
              <CheckCircle2 className="w-4 h-4" />
              {joining ? 'Validando…' : 'Unirme con código'}
            </button>

            <button
              type="button"
              onClick={() => setEscanerAbierto(true)}
              className="bg-[#E1EFE6] hover:bg-[#d3e7da] text-[#2D5A43] text-xs font-bold px-4 py-3 rounded-full flex items-center justify-center gap-2 transition-colors cursor-pointer whitespace-nowrap"
            >
              <QrCode className="w-4 h-4" />
              <span>Escanear QR</span>
            </button>
          </div>
        </div>

        {joinError && (
          <p className="text-sm text-red-700 bg-red-50 border border-red-200 rounded-xl p-3">
            {joinError}
          </p>
        )}
      </div>

      {escanerAbierto && (
        <div className="fixed inset-0 bg-stone-900/70 z-50 flex items-center justify-center p-4">
          <div className="bg-white rounded-3xl max-w-sm w-full p-6 space-y-4 shadow-xl">
            <div className="flex items-center justify-between">
              <span className="font-serif font-bold text-lg text-stone-900 flex items-center gap-2">
                <Camera className="w-5 h-5 text-[#2D5A43]" /> Escanear QR de comunidad
              </span>
              <button
                type="button"
                onClick={() => setEscanerAbierto(false)}
                className="p-1.5 rounded-full bg-stone-100 text-stone-500 cursor-pointer"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
            <div className="aspect-square bg-stone-900 rounded-2xl flex flex-col items-center justify-center p-6 text-center">
              <div className="w-44 h-44 border-2 border-[#E1EFE6] rounded-2xl flex items-center justify-center">
                <QrCode className="w-20 h-20 text-white/30" />
              </div>
              <p className="text-[11px] text-stone-300 mt-4">
                Enfoca el código QR publicado en la conserjería de tu edificio
              </p>
            </div>
            <button
              type="button"
              onClick={() => setEscanerAbierto(false)}
              className="w-full border border-stone-200 text-stone-700 text-xs font-semibold py-2.5 rounded-full cursor-pointer"
            >
              Cancelar
            </button>
          </div>
        </div>
      )}

      <div className="space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="font-serif font-bold text-xl text-stone-900">Mis comunidades</h2>
          <span className="text-xs font-bold text-[#2D5A43]">{misComunidades.length} activas</span>
        </div>

        {loading && <p className="text-sm text-stone-500">Cargando tus comunidades…</p>}
        {error && (
          <p className="text-sm text-red-700 bg-red-50 border border-red-200 rounded-xl p-3">
            No se pudieron cargar tus comunidades: {error}
          </p>
        )}
        {!loading && !error && misComunidades.length === 0 && (
          <div className="bg-white rounded-2xl border border-stone-200/80 p-8 text-center space-y-2">
            <p className="font-serif font-bold text-lg text-stone-800">
              Aún no perteneces a ninguna comunidad
            </p>
            <p className="text-xs text-stone-500 max-w-md mx-auto">
              Solicita el código o escanea el QR de tu edificio para ver sus compras colectivas activas.
            </p>
          </div>
        )}

        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
          {misComunidades.map((comunidad) => (
            <div
              key={comunidad.id}
              className="bg-white rounded-2xl overflow-hidden border border-stone-200/80 shadow-sm hover:shadow-md transition-shadow flex flex-col justify-between"
            >
              <div>
                <div className="relative h-44 bg-stone-200">
                  <img
                    src={comunidad.image_url || comunidad.imagen || IMAGEN_COMUNIDAD}
                    alt={comunidad.name}
                    className="w-full h-full object-cover"
                    onError={(e) => { e.currentTarget.src = IMAGEN_COMUNIDAD; }}
                  />
                </div>
                <div className="p-5 space-y-2">
                  <h3 className="font-serif font-bold text-xl text-stone-900">{comunidad.name}</h3>
                  <p className="text-xs text-stone-600 leading-relaxed pt-1">
                    {comunidad.description || 'Juntamos pedidos comunitarios para comprar al por mayor y reducir el precio por unidad.'}
                  </p>
                  <p className="text-xs text-stone-500 flex items-center gap-1 pt-1">
                    <MapPin className="w-3.5 h-3.5" />
                    {comunidad.location || 'Concepción'}
                  </p>
                </div>
              </div>
              <div className="p-5 pt-0">
                <button
                  type="button"
                  onClick={() => onVerComunidad(comunidad)}
                  className="w-full bg-[#2D5A43] hover:bg-[#234734] text-white text-xs font-semibold py-3 rounded-full flex items-center justify-center gap-2 transition-colors cursor-pointer"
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