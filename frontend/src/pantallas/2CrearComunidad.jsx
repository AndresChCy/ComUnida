import { useState } from 'react';
import { ArrowLeft, Building2, ShieldCheck, QrCode, CheckCircle2, AlertCircle } from 'lucide-react';
import { apiPost } from '../api';
import { getCurrentUserId } from '../sesion';

export default function CrearComunidad({ onVolver, onCreada }) {
  const [paso, setPaso] = useState(1);
  const [name, setName] = useState('');
  const [location, setLocation] = useState('Concepción');
  const [description, setDescription] = useState('');
  const [horarioRecepcion, setHorarioRecepcion] = useState('Conserjería • Lun a Sáb 18:00 - 21:00');
  const [vinculo, setVinculo] = useState('Administrador del edificio');
  const [unidadResponsable, setUnidadResponsable] = useState('');
  const [confirmaConserjeria, setConfirmaConserjeria] = useState(false);
  const [aceptaResponsabilidad, setAceptaResponsabilidad] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [comunidadCreada, setComunidadCreada] = useState(null);

  function validarPaso1() {
    setError('');
    if (!name.trim() || !location.trim() || !horarioRecepcion.trim()) {
      setError('Completa el nombre, dirección/comuna y protocolo de recepción.');
      return;
    }
    setPaso(2);
  }

  async function crearComunidadVerificada() {
    setError('');
    if (!unidadResponsable.trim()) {
      setError('Indica tu departamento, casa o rol de administración.');
      return;
    }
    if (!confirmaConserjeria || !aceptaResponsabilidad) {
      setError('Debes aceptar ambas validaciones para habilitar la comunidad privada.');
      return;
    }

    setSaving(true);
    try {
      const descripcionCompleta = [
        description.trim(),
        `Recepción: ${horarioRecepcion.trim()}`,
        `Coordinador (${vinculo} - ${unidadResponsable.trim()})`,
      ].filter(Boolean).join(' · ');

      const created = await apiPost('/communities/', {
        name: name.trim(),
        location: location.trim(),
        description: descripcionCompleta,
        created_by: getCurrentUserId(),
      });
      setComunidadCreada(created);
      setPaso(3);
    } catch (e) {
      setError(e.message);
    } finally {
      setSaving(false);
    }
  }

  const codigoMostrado = comunidadCreada?.invite_code || comunidadCreada?.id?.slice(0, 8).toUpperCase();

  return (
    <div className="max-w-2xl mx-auto space-y-6">
      <div className="flex items-center gap-4 bg-white p-4 md:p-6 rounded-2xl border border-stone-200/80 shadow-sm">
        <button
          type="button"
          onClick={onVolver}
          className="p-2 rounded-xl bg-stone-100 hover:bg-stone-200 text-stone-700 transition-colors cursor-pointer"
          title="Volver"
        >
          <ArrowLeft className="w-5 h-5" />
        </button>
        <div>
          <span className="text-xs tracking-wider uppercase font-bold text-[#535BE0]">
            ALTA PRIVADA • PASO {paso} DE 3
          </span>
          <h1 className="font-serif text-2xl font-bold text-stone-900">Solicitar nueva comunidad</h1>
        </div>
      </div>

      {paso === 1 && (
        <div className="bg-white p-6 rounded-2xl border border-stone-200/80 shadow-sm space-y-4">
          <div className="flex items-center gap-2 border-b border-stone-100 pb-3">
            <Building2 className="w-5 h-5 text-[#535BE0]" />
            <h2 className="font-serif font-bold text-lg text-stone-900">1. Datos del recinto y recepción</h2>
          </div>

          <label className="block space-y-1.5 text-xs">
            <span className="font-semibold text-stone-700">Nombre de la comunidad / edificio *</span>
            <input
              required
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="Ej. Comunidad Los Aromos"
              className="w-full bg-stone-50 border border-stone-200 rounded-xl p-3 text-sm focus:outline-none focus:ring-2 focus:ring-[#535BE0] focus:bg-white"
            />
          </label>

          <label className="block space-y-1.5 text-xs">
            <span className="font-semibold text-stone-700">Dirección y comuna *</span>
            <input
              required
              value={location}
              onChange={(e) => setLocation(e.target.value)}
              placeholder="Ej. Av. Chacabuco 920, Concepción"
              className="w-full bg-stone-50 border border-stone-200 rounded-xl p-3 text-sm focus:outline-none focus:ring-2 focus:ring-[#535BE0] focus:bg-white"
            />
          </label>

          <label className="block space-y-1.5 text-xs">
            <span className="font-semibold text-stone-700">Protocolo y horario de recepción en conserjería *</span>
            <input
              required
              value={horarioRecepcion}
              onChange={(e) => setHorarioRecepcion(e.target.value)}
              className="w-full bg-stone-50 border border-stone-200 rounded-xl p-3 text-sm focus:outline-none focus:ring-2 focus:ring-[#535BE0] focus:bg-white"
            />
          </label>

          <label className="block space-y-1.5 text-xs">
            <span className="font-semibold text-stone-700">Descripción breve</span>
            <textarea
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              rows="3"
              className="w-full bg-stone-50 border border-stone-200 rounded-xl p-3 text-sm focus:outline-none focus:ring-2 focus:ring-[#535BE0] focus:bg-white resize-none"
            />
          </label>

          {error && <p className="text-sm text-red-700 bg-red-50 border border-red-200 rounded-xl p-3">{error}</p>}

          <button
            type="button"
            onClick={validarPaso1}
            className="w-full bg-[#535BE0] hover:bg-[#191F8A] text-white font-semibold py-3.5 rounded-full text-xs cursor-pointer"
          >
            Continuar a verificación de responsable
          </button>
        </div>
      )}

      {paso === 2 && (
        <div className="bg-white p-6 rounded-2xl border border-stone-200/80 shadow-sm space-y-4">
          <div className="flex items-center gap-2 border-b border-stone-100 pb-3">
            <ShieldCheck className="w-5 h-5 text-[#535BE0]" />
            <h2 className="font-serif font-bold text-lg text-stone-900">2. Validación de vínculo y responsabilidad</h2>
          </div>

          <div className="bg-amber-50 border border-amber-200 rounded-xl p-3.5 flex gap-2.5 text-xs text-amber-900">
            <AlertCircle className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
            <p>
              Las comunidades son cerradas. Quedarás registrado como coordinador inicial y serás responsable de difundir el código/QR solo entre residentes verificados.
            </p>
          </div>

          <label className="block space-y-1.5 text-xs">
            <span className="font-semibold text-stone-700">Vínculo con el recinto *</span>
            <select
              value={vinculo}
              onChange={(e) => setVinculo(e.target.value)}
              className="w-full bg-stone-50 border border-stone-200 rounded-xl p-3 text-sm"
            >
              <option>Administrador del edificio</option>
              <option>Miembro del Comité de Administración</option>
              <option>Residente delegado</option>
            </select>
          </label>

          <label className="block space-y-1.5 text-xs">
            <span className="font-semibold text-stone-700">Departamento / Casa / Rol administrativo *</span>
            <input
              required
              value={unidadResponsable}
              onChange={(e) => setUnidadResponsable(e.target.value)}
              placeholder="Ej. Depto 504 - Torre B"
              className="w-full bg-stone-50 border border-stone-200 rounded-xl p-3 text-sm focus:outline-none focus:ring-2 focus:ring-[#535BE0] focus:bg-white"
            />
          </label>

          <label className="flex items-start gap-2.5 text-xs text-stone-700 cursor-pointer pt-1">
            <input
              type="checkbox"
              checked={confirmaConserjeria}
              onChange={(e) => setConfirmaConserjeria(e.target.checked)}
              className="mt-0.5 accent-[#535BE0]"
            />
            <span>
              Confirmo que el punto de entrega cuenta con autorización para recibir compras consolidadas en el horario declarado.
            </span>
          </label>

          <label className="flex items-start gap-2.5 text-xs text-stone-700 cursor-pointer">
            <input
              type="checkbox"
              checked={aceptaResponsabilidad}
              onChange={(e) => setAceptaResponsabilidad(e.target.checked)}
              className="mt-0.5 accent-[#535BE0]"
            />
            <span>Asumo el rol de coordinador inicial y el resguardo del código privado de invitación.</span>
          </label>

          {error && <p className="text-sm text-red-700 bg-red-50 border border-red-200 rounded-xl p-3">{error}</p>}

          <div className="flex gap-3 pt-2">
            <button
              type="button"
              onClick={() => setPaso(1)}
              className="px-5 py-3 rounded-full border border-stone-200 text-xs font-semibold text-stone-600 cursor-pointer"
            >
              Atrás
            </button>
            <button
              type="button"
              disabled={saving}
              onClick={crearComunidadVerificada}
              className="flex-1 bg-[#535BE0] hover:bg-[#191F8A] disabled:bg-stone-300 text-white font-semibold py-3.5 rounded-full text-xs cursor-pointer"
            >
              {saving ? 'Creando comunidad…' : 'Verificar y crear comunidad privada'}
            </button>
          </div>
        </div>
      )}

      {paso === 3 && comunidadCreada && (
        <div className="bg-white p-6 sm:p-8 rounded-2xl border border-stone-200/80 shadow-sm text-center space-y-5">
          <CheckCircle2 className="w-12 h-12 text-[#535BE0] mx-auto" />
          <div className="space-y-1">
            <h2 className="font-serif text-2xl font-bold text-stone-900">Comunidad privada activada</h2>
            <p className="text-xs text-stone-600">Comparte este código o QR únicamente con vecinos de tu comunidad.</p>
          </div>
          <div className="bg-[#F7F5F0] border border-stone-200 rounded-2xl p-5 max-w-xs mx-auto space-y-3">
            <div className="w-32 h-32 bg-white rounded-xl border border-stone-200 mx-auto flex items-center justify-center">
              <QrCode className="w-20 h-20 text-[#535BE0]" />
            </div>
            <div>
              <span className="text-[10px] uppercase tracking-wider text-stone-400 font-bold block">Código único</span>
              <span className="font-mono text-xl font-bold text-[#535BE0]">{codigoMostrado}</span>
            </div>
          </div>
          <button
            type="button"
            onClick={() => onCreada(comunidadCreada)}
            className="w-full bg-[#535BE0] hover:bg-[#191F8A] text-white font-semibold py-3.5 rounded-full text-xs cursor-pointer"
          >
            Ir a {comunidadCreada.name}
          </button>
        </div>
      )}
    </div>
  );
}