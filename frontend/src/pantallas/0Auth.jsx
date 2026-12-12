import { useState } from 'react';
import { Lock, Mail, User, ArrowRight, IdCard, Phone } from 'lucide-react';
import { api, apiPost, ApiError } from '../api';
import { guardarSesion, usuarioDesdePerfil } from '../sesion';
import { validarRut } from '../rut';

const CLASE_INPUT =
  'w-full bg-stone-50 border border-stone-200 rounded-xl py-3 pl-10 pr-4 text-sm focus:outline-none focus:ring-2 focus:ring-[#535BE0] focus:bg-white';

export default function Auth({ onAutenticado, aviso = '' }) {
  const [modo, setModo] = useState('login');
  const [nombre, setNombre] = useState('');
  const [apellido, setApellido] = useState('');
  const [rut, setRut] = useState('');
  const [telefono, setTelefono] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [aceptaPrivacidad, setAceptaPrivacidad] = useState(true);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [info, setInfo] = useState('');

  function cambiarModo(nuevo) {
    setModo(nuevo);
    setError('');
    setInfo('');
  }

  // Reglas del gateway: contraseña de 10 a 128 caracteres que no contenga el correo; teléfono de 8 a 15 dígitos.
  function validarRegistro() {
    if (!nombre.trim() || !apellido.trim()) return 'Ingresa tu nombre y tu apellido.';
    if (!validarRut(rut)) return 'El RUT no es válido. Revisa el número y el dígito verificador.';
    if (telefono.trim()) {
      const digitos = telefono.replace(/\D/g, '').length;
      if (digitos < 8 || digitos > 15) return 'El teléfono debe tener entre 8 y 15 dígitos.';
    }
    if (password.length < 10 || password.length > 128) return 'La contraseña debe tener entre 10 y 128 caracteres.';
    if (password.toLowerCase().includes(email.trim().toLowerCase())) return 'La contraseña no puede contener tu correo.';
    if (!aceptaPrivacidad) return 'Debes aceptar la política de protección de datos personales.';
    return '';
  }

  async function iniciarSesion() {
    // Único endpoint que no es JSON: formulario con `username` (el correo) y `password`.
    const { access_token: token } = await api('/auth/login', {
      method: 'POST',
      form: { username: email.trim(), password },
      auth: false,
    });
    // El token aún no está guardado: se pasa explícito para pedir el perfil (de ahí sale el id de la persona).
    const perfil = await api('/users/me', { token });
    const user = usuarioDesdePerfil(perfil);
    guardarSesion({ token, user });
    onAutenticado(user);
  }

  async function submit(e) {
    e.preventDefault();
    setError('');
    setInfo('');

    if (modo === 'registro') {
      const problema = validarRegistro();
      if (problema) {
        setError(problema);
        return;
      }
    }

    setLoading(true);
    try {
      if (modo === 'registro') {
        // El registro no inicia sesión: después se hace login con las mismas credenciales.
        await apiPost(
          '/auth/register',
          {
            email: email.trim(),
            password,
            rut: rut.trim(),
            first_name: nombre.trim(),
            last_name: apellido.trim(),
            phone: telefono.trim() || null,
          },
          { auth: false },
        );
      }
      await iniciarSesion();
    } catch (err) {
      if (err instanceof ApiError && err.code === 'LOGIN_USER_NOT_VERIFIED' && modo === 'registro') {
        // Cuenta creada, pero este despliegue exige verificar el correo antes de entrar.
        setModo('login');
        setInfo('Cuenta creada. Revisa tu correo para verificarla y luego inicia sesión.');
      } else {
        setError(err.message);
      }
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="min-h-screen bg-[#F7F5F0] flex flex-col justify-center items-center px-4 py-8">
      <div className="w-full max-w-md space-y-6">
        <div className="text-center space-y-2">
          <div className="w-12 h-12 rounded-2xl bg-[#191F8A] text-white flex items-center justify-center mx-auto shadow-sm">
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
          <b> <h1 className="font-['Timmana',sans-serif] text-3xl font-bold text-stone-900"> ComUnida </h1> </b>
          <p className="text-xs text-stone-500">Compras colectivas privadas para edificios y barrios</p>
        </div>

        <div className="bg-white rounded-3xl p-6 sm:p-8 border border-stone-200/80 shadow-sm space-y-5">
          <div className="grid grid-cols-2 bg-stone-100 p-1 rounded-xl text-xs font-semibold">
            <button
              type="button"
              onClick={() => cambiarModo('login')}
              className={`py-2 rounded-lg transition-all cursor-pointer ${
                modo === 'login' ? 'bg-white text-[#535BE0] shadow-sm' : 'text-stone-500'
              }`}
            >
              Iniciar sesión
            </button>
            <button
              type="button"
              onClick={() => cambiarModo('registro')}
              className={`py-2 rounded-lg transition-all cursor-pointer ${
                modo === 'registro' ? 'bg-white text-[#535BE0] shadow-sm' : 'text-stone-500'
              }`}
            >
              Crear cuenta
            </button>
          </div>

          {(info || aviso) && (
            <p className="text-sm text-[#191F8A] bg-[#E1E2FA]/60 border border-[#535BE0]/20 rounded-xl p-3">{info || aviso}</p>
          )}

          <form onSubmit={submit} className="space-y-4">
            {modo === 'registro' && (
              <>
                <div className="grid grid-cols-2 gap-3">
                  <label className="block space-y-1 text-xs">
                    <span className="font-semibold text-stone-700">Nombre *</span>
                    <div className="relative">
                      <input
                        required
                        type="text"
                        autoComplete="given-name"
                        maxLength={100}
                        value={nombre}
                        onChange={(e) => setNombre(e.target.value)}
                        placeholder="Camila"
                        className={CLASE_INPUT}
                      />
                      <User className="w-4 h-4 text-stone-400 absolute left-3.5 top-3.5" />
                    </div>
                  </label>
                  <label className="block space-y-1 text-xs">
                    <span className="font-semibold text-stone-700">Apellido *</span>
                    <input
                      required
                      type="text"
                      autoComplete="family-name"
                      maxLength={100}
                      value={apellido}
                      onChange={(e) => setApellido(e.target.value)}
                      placeholder="Soto"
                      className="w-full bg-stone-50 border border-stone-200 rounded-xl py-3 px-4 text-sm focus:outline-none focus:ring-2 focus:ring-[#535BE0] focus:bg-white"
                    />
                  </label>
                </div>

                <label className="block space-y-1 text-xs">
                  <span className="font-semibold text-stone-700">RUT *</span>
                  <div className="relative">
                    <input
                      required
                      type="text"
                      maxLength={16}
                      value={rut}
                      onChange={(e) => setRut(e.target.value)}
                      placeholder="12.345.678-5"
                      className={CLASE_INPUT}
                    />
                    <IdCard className="w-4 h-4 text-stone-400 absolute left-3.5 top-3.5" />
                  </div>
                </label>

                <label className="block space-y-1 text-xs">
                  <span className="font-semibold text-stone-700">Teléfono (opcional)</span>
                  <div className="relative">
                    <input
                      type="tel"
                      autoComplete="tel"
                      maxLength={30}
                      value={telefono}
                      onChange={(e) => setTelefono(e.target.value)}
                      placeholder="+56 9 1234 5678"
                      className={CLASE_INPUT}
                    />
                    <Phone className="w-4 h-4 text-stone-400 absolute left-3.5 top-3.5" />
                  </div>
                </label>
              </>
            )}

            <label className="block space-y-1 text-xs">
              <span className="font-semibold text-stone-700">Correo electrónico *</span>
              <div className="relative">
                <input
                  required
                  type="email"
                  autoComplete="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="vecino@correo.cl"
                  className="w-full bg-stone-50 border border-stone-200 rounded-xl py-3 pl-10 pr-4 text-sm focus:outline-none focus:ring-2 focus:ring-[#535BE0] focus:bg-white"
                />
                <Mail className="w-4 h-4 text-stone-400 absolute left-3.5 top-3.5" />
              </div>
            </label>

            <label className="block space-y-1 text-xs">
              <span className="font-semibold text-stone-700">Contraseña *{modo === 'registro' && <span className="font-normal text-stone-400"> (mínimo 10 caracteres)</span>}</span>
              <div className="relative">
                <input
                  required
                  type="password"
                  autoComplete={modo === 'login' ? 'current-password' : 'new-password'}
                  minLength={modo === 'registro' ? 10 : undefined}
                  maxLength={128}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="••••••••"
                  className="w-full bg-stone-50 border border-stone-200 rounded-xl py-3 pl-10 pr-4 text-sm focus:outline-none focus:ring-2 focus:ring-[#535BE0] focus:bg-white"
                />
                <Lock className="w-4 h-4 text-stone-400 absolute left-3.5 top-3.5" />
              </div>
            </label>

            {modo === 'registro' && (
              <label className="flex items-start gap-2.5 text-[11px] text-stone-600 cursor-pointer pt-1">
                <input
                  type="checkbox"
                  checked={aceptaPrivacidad}
                  onChange={(e) => setAceptaPrivacidad(e.target.checked)}
                  className="mt-0.5 accent-[#535BE0]"
                />
                <span>
                  Acepto el tratamiento mínimo de mis datos personales y el derecho a solicitar su eliminación total según la Ley de Protección de Datos.
                </span>
              </label>
            )}

            {error && (
              <p className="text-sm text-red-700 bg-red-50 border border-red-200 rounded-xl p-3">
                {error}
              </p>
            )}

            <button
              disabled={loading}
              className="w-full bg-[#535BE0] hover:bg-[#191F8A] disabled:bg-stone-300 text-white text-sm font-semibold py-3.5 rounded-full flex items-center justify-center gap-2 shadow-sm transition-colors cursor-pointer"
            >
              {loading ? 'Verificando…' : modo === 'login' ? 'Ingresar' : 'Registrarme y continuar'}
              <ArrowRight className="w-4 h-4" />
            </button>
          </form>
        </div>

      </div>
    </div>
  );
}