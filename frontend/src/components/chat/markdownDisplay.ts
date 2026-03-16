export function normalizeMarkdownForDisplay(text: string): string {
  if (!text) return "";
  let out = text;

  // Expande listas inline tipo:
  // "Detalles: - **Servicio:** X - **Total:** Y"
  // para que ReactMarkdown las renderice como lista.
  const inlineBulletSepRe = /\s-\s(?=(?:\*\*|[A-ZÁÉÍÓÚÑ]))/g;
  const bulletMatches = [...out.matchAll(inlineBulletSepRe)];
  if (bulletMatches.length >= 2) {
    out = out.replace(inlineBulletSepRe, "\n- ");
    // Si tras la lista viene un encabezado en negrita inline, forzamos salto.
    out = out.replace(
      /([^\n-])\s(?=\*\*[A-ZÁÉÍÓÚÑ][^*\n]{0,80}\*\*)/g,
      "$1\n",
    );
  }

  // Expande listas numeradas inline tipo:
  // "Pasos: 1. Abrir app 2. Elegir opción 3. Confirmar"
  // Solo si parece una secuencia corta y consecutiva para evitar falsos positivos.
  const inlineOrderedItemRe = /(?:^|\s)(\d+)\.\s(?=\S)/g;
  const orderedMatches = [...out.matchAll(inlineOrderedItemRe)];
  if (orderedMatches.length >= 2) {
    const numbers = orderedMatches
      .map((m) => Number(m[1]))
      .filter((n) => Number.isFinite(n));
    const isSequential =
      numbers.length >= 2 &&
      numbers.every((n, i) => (i === 0 ? true : n === numbers[i - 1] + 1));
    const isReasonableRange = numbers[numbers.length - 1] <= 50;
    if (isSequential && isReasonableRange) {
      out = out.replace(/\s(\d+\.\s(?=\S))/g, "\n$1");
    }
  }

  // En listas numeradas markdown ya separadas por líneas en blanco:
  // 1. Item A
  //
  // 2. Item B
  // => colapsa el salto doble entre ítems consecutivos.
  out = out.replace(
    /^(\s*\d+[.)]\s+.*)\n(?:[ \t]*\n)+(?=\s*\d+[.)]\s+)/gm,
    "$1\n",
  );

  out = out.replace(/\\\[(.*?)\\\]/gs, (_m, inner) => `\n${inner}\n`);
  out = out.replace(/\\\((.*?)\\\)/gs, (_m, inner) => inner);
  out = out.replace(/\\text\{([^}]*)\}/g, "$1");
  out = out.replace(/\\times/g, "x");
  out = out.replace(/\\cdot/g, "x");
  out = out.replace(/\\max/g, "max");
  out = out.replace(/\\min/g, "min");
  out = out.replace(/\\,/g, " ");
  return out;
}
