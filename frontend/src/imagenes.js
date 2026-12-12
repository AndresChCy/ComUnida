// El API del catálogo no entrega imágenes. Las fotos de /public/productos corresponden a productos de la
// demostración; se asocian por palabras del nombre. Si no hay coincidencia, la interfaz muestra un ícono.
const quitarTildes = (texto) => texto.normalize('NFD').replace(/[\u0300-\u036f]/g, '');

// Orden importa: la primera regla que coincide gana (p. ej. «arroz integral» antes que «arroz»).
const REGLAS = [
  { archivo: 'aceite-vegetal-900ml', todas: ['aceite'] },
  { archivo: 'agua-sin-gas-1500ml', todas: ['agua'] },
  { archivo: 'arroz-integral-1kg', todas: ['arroz', 'integral'] },
  { archivo: 'arroz-grado1-1kg', todas: ['arroz'] },
  { archivo: 'arvejas-secas-1kg', todas: ['arveja'] },
  { archivo: 'atun-lomitos-170g', todas: ['atun'] },
  { archivo: 'avena-500g', todas: ['avena'] },
  { archivo: 'azucar-granulada-1kg', todas: ['azucar'] },
  { archivo: 'cafe-instantaneo-170g', todas: ['cafe'] },
  { archivo: 'cloro-1l', todas: ['cloro'] },
  { archivo: 'detergente-ropa-3kg', todas: ['detergente'] },
  { archivo: 'fideos-espagueti-400g', alguna: ['fideo', 'espagueti'] },
  { archivo: 'garbanzos-1kg', todas: ['garbanzo'] },
  { archivo: 'harina-sin-polvos-1kg', todas: ['harina'] },
  { archivo: 'jurel-conserva-425g', todas: ['jurel'] },
  { archivo: 'lavaloza-750ml', alguna: ['lavaloza', 'lavavajilla'] },
  { archivo: 'leche-entera-1l', todas: ['leche'] },
  { archivo: 'lentejas-1kg', todas: ['lenteja'] },
  { archivo: 'papel-higienico-24', todas: ['papel', 'higienico'] },
  { archivo: 'porotos-negros-1kg', todas: ['poroto'] },
  { archivo: 'sal-mar-1kg', alguna: ['sal marina', 'sal de mar', 'sal mar', 'sal'] },
  { archivo: 'salsa-tomate-200g', alguna: ['salsa', 'tomate'] },
  { archivo: 'te-negro-100', alguna: ['te negro', 'te'] },
];

export function imagenProducto(nombre) {
  const texto = ` ${quitarTildes(String(nombre || '').toLowerCase()).replace(/[^a-z0-9]+/g, ' ')} `;
  // Palabras de más de 3 letras coinciden por prefijo (lenteja → lentejas); las cortas, solo completas (sal ≠ sales).
  const tiene = (palabra) => texto.includes(` ${palabra} `) || (palabra.length > 3 && texto.includes(` ${palabra}`));
  const regla = REGLAS.find((r) => (r.todas ? r.todas.every(tiene) : r.alguna.some(tiene)));
  return regla ? `/productos/${regla.archivo}.png` : null;
}
