import { AlertTriangle, Loader2, Package } from 'lucide-react';
import { describirError } from '../api/client';

export function Cargando({ texto = 'Cargando...' }) {
  return (
    <div className="flex items-center justify-center gap-2 py-16 text-sm text-stone-500" role="status">
      <Loader2 className="w-5 h-5 animate-spin text-[#2D5A43]" />
      {texto}
    </div>
  );
}

export function CajaError({ error, onReintentar, className = '' }) {
  if (!error) return null;

  const { titulo, detalle } = describirError(error);

  return (
    <div
      role="alert"
      className={`bg-red-50 border border-red-200 text-red-800 rounded-2xl p-4 flex items-start gap-3 ${className}`}
    >
      <AlertTriangle className="w-5 h-5 shrink-0 mt-0.5" />
      <div className="flex-1 space-y-1">
        <p className="text-sm font-semibold">{titulo}</p>
        {detalle && <p className="text-xs text-red-700/80 break-words">Detalle del servidor: {detalle}</p>}
      </div>
      {onReintentar && (
        <button
          type="button"
          onClick={onReintentar}
          className="text-xs font-bold underline hover:no-underline cursor-pointer"
        >
          Reintentar
        </button>
      )}
    </div>
  );
}

export function Aviso({ children, tono = 'info', className = '' }) {
  const estilos = {
    info: 'bg-[#E1EFE6]/60 border-[#2D5A43]/20 text-stone-700',
    alerta: 'bg-amber-50 border-amber-200 text-amber-900',
  };

  return (
    <div className={`border rounded-2xl p-4 text-xs leading-relaxed ${estilos[tono]} ${className}`}>
      {children}
    </div>
  );
}

export function BarraProgreso({ porcentaje }) {
  return (
    <div className="w-full h-2 bg-stone-200 rounded-full overflow-hidden">
      <div
        className="h-full bg-[#2D5A43] rounded-full transition-all"
        style={{ width: `${Math.min(porcentaje, 100)}%` }}
      />
    </div>
  );
}

export function Avatar({ iniciales, className = '' }) {
  return (
    <div
      className={`rounded-full bg-[#E1EFE6] text-[#2D5A43] font-bold flex items-center justify-center border border-[#2D5A43]/20 shrink-0 ${className}`}
    >
      {iniciales}
    </div>
  );
}

// El backend no guarda imágenes: se muestra un bloque con icono.
export function PanelIcono({ icono: Icono = Package, className = '' }) {
  return (
    <div className={`${className} bg-[#E1EFE6] flex items-center justify-center`}>
      <Icono className="w-10 h-10 text-[#2D5A43]/50" />
    </div>
  );
}

// Portada de comunidad: color estable derivado del id y la inicial del nombre.
const PORTADAS = [
  'from-[#2D5A43] to-[#5E9B7A]',
  'from-[#C0603A] to-[#E0A07F]',
  'from-[#3F6C8C] to-[#8DB7D3]',
  'from-[#7A5C2E] to-[#C9A66B]',
  'from-[#5B4B8A] to-[#A99BD3]',
];

export function PortadaComunidad({ comunidad, className = '' }) {
  const indice = [...comunidad.id].reduce((suma, c) => suma + c.charCodeAt(0), 0) % PORTADAS.length;

  return (
    <div
      className={`${className} bg-gradient-to-br ${PORTADAS[indice]} flex items-center justify-center`}
      aria-hidden="true"
    >
      <span className="font-serif font-bold text-6xl text-white/80">
        {comunidad.name.trim().charAt(0).toUpperCase()}
      </span>
    </div>
  );
}

export const clasesCampo =
  'w-full bg-stone-50 border border-stone-200 rounded-xl p-3 text-stone-800 focus:outline-none focus:ring-2 focus:ring-[#2D5A43] focus:bg-white';
