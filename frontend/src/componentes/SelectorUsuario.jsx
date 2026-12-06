import { useEffect, useRef, useState } from 'react';
import { Check, ChevronDown, UserRound } from 'lucide-react';
import { useUsuario } from '../usuarios/UsuarioContext';
import { USUARIOS_DEMO, esUuid } from '../usuarios/usuariosDemo';
import { Avatar } from './ui';

// Sustituye al login mientras no exista el microservicio Users: permite elegir
// con qué usuario de prueba se hacen las peticiones (o pegar cualquier UUID).
export default function SelectorUsuario() {
  const usuario = useUsuario();
  const [abierto, setAbierto] = useState(false);
  const [otroId, setOtroId] = useState('');
  const [errorOtro, setErrorOtro] = useState(false);
  const contenedor = useRef(null);

  useEffect(() => {
    if (!abierto) return undefined;

    const alHacerClic = (evento) => {
      if (!contenedor.current?.contains(evento.target)) setAbierto(false);
    };
    const alPulsarTecla = (evento) => {
      if (evento.key === 'Escape') setAbierto(false);
    };

    document.addEventListener('mousedown', alHacerClic);
    document.addEventListener('keydown', alPulsarTecla);

    return () => {
      document.removeEventListener('mousedown', alHacerClic);
      document.removeEventListener('keydown', alPulsarTecla);
    };
  }, [abierto]);

  const elegir = (id) => {
    usuario.cambiarUsuario(id);
    setAbierto(false);
  };

  const usarOtro = (evento) => {
    evento.preventDefault();

    if (!esUuid(otroId)) {
      setErrorOtro(true);
      return;
    }

    setErrorOtro(false);
    setOtroId('');
    elegir(otroId);
  };

  const esDemo = USUARIOS_DEMO.some((demo) => demo.id === usuario.id);

  return (
    <div className="relative" ref={contenedor}>
      <button
        type="button"
        onClick={() => setAbierto((valor) => !valor)}
        aria-haspopup="menu"
        aria-expanded={abierto}
        title="Cambiar de usuario (modo de pruebas)"
        className="flex items-center gap-2 rounded-full pl-1 pr-2 py-1 hover:bg-stone-100 transition-colors cursor-pointer"
      >
        <Avatar iniciales={usuario.iniciales} className="w-9 h-9 text-xs" />
        <span className="hidden sm:block text-left leading-tight">
          <span className="block text-xs font-semibold text-stone-800">{usuario.nombre}</span>
          <span className="block text-[10px] text-stone-400">Usuario de prueba</span>
        </span>
        <ChevronDown className="w-4 h-4 text-stone-400" />
      </button>

      {abierto && (
        <div
          role="menu"
          className="absolute right-0 mt-2 w-72 bg-white border border-stone-200 rounded-2xl shadow-lg p-2 z-50"
        >
          <p className="px-3 pt-2 pb-1 text-[10px] uppercase tracking-wider font-bold text-stone-400">
            Actuar como...
          </p>

          {USUARIOS_DEMO.map((demo) => (
            <button
              key={demo.id}
              type="button"
              role="menuitem"
              onClick={() => elegir(demo.id)}
              className="w-full flex items-center gap-3 px-3 py-2 rounded-xl hover:bg-stone-50 text-left cursor-pointer"
            >
              <Avatar
                iniciales={demo.nombre
                  .split(' ')
                  .map((p) => p[0])
                  .join('')}
                className="w-8 h-8 text-[11px]"
              />
              <span className="flex-1 text-sm text-stone-800">{demo.nombre}</span>
              {demo.id === usuario.id && <Check className="w-4 h-4 text-[#2D5A43]" />}
            </button>
          ))}

          <form onSubmit={usarOtro} className="border-t border-stone-100 mt-2 pt-3 px-3 pb-2 space-y-2">
            <label className="text-[11px] font-semibold text-stone-600 flex items-center gap-1">
              <UserRound className="w-3.5 h-3.5" /> Otro usuario (UUID)
            </label>
            <div className="flex gap-2">
              <input
                type="text"
                value={otroId}
                onChange={(e) => setOtroId(e.target.value)}
                placeholder="xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx"
                spellCheck={false}
                className="min-w-0 flex-1 bg-stone-50 border border-stone-200 rounded-lg px-2 py-1.5 text-[11px] font-mono focus:outline-none focus:ring-2 focus:ring-[#2D5A43]"
              />
              <button
                type="submit"
                className="text-xs font-semibold bg-[#2D5A43] hover:bg-[#234734] text-white px-3 rounded-lg cursor-pointer"
              >
                Usar
              </button>
            </div>
            {errorOtro && <p className="text-[11px] text-red-600">Ese no es un UUID válido.</p>}
            {!esDemo && (
              <p className="text-[11px] text-stone-500 break-all">Actual: {usuario.id}</p>
            )}
          </form>
        </div>
      )}
    </div>
  );
}
