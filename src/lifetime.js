// Equipment lifetime (Justifikasi Peralatan Listrik / Kontrol Instrument): [label, pattern, tua from (years), sangat tua above (years)].
// Checked in order; the first match wins. AVR and hour-based items (rotor, MV motor winding) are not assessed.
export const lifetimeRules = [
  ['skip', /\bAVR\b|\bROTOR\b|MOTOR WINDING/],
  ['HV Bushing Trafo', /\bBUSHING\b/, 15, 20],
  ['LA', /LIGHTNING ARRESTER|SURGE ARRESTER|\bLA\b/, 10, 15],
  ['CT, PT, dan CVT', /CURRENT TRANSFORMER|VOLTAGE TRANSFORMER|POTENTIAL TRANSFORMER|\bCVT\b/, 15, 25],
  ['PMT dan PMS', /CIRCUIT BREAKER|DISCONNECTING SWITCH|\bPMT\b|\bPMS\b/, 15, 20],
  ['Generator Stator Winding', /\bSTATOR\b/, 20, 30],
  ['Electrical protection', /ELECTRICAL PROTECTION|GENERATOR PROTECTION|PROTECTION RELAY|^PROTECTION EQUIPMENT|PROTECTION INSTRUMENT/, 10, 15],
  ['Trafo', /\bTRAFO\b|TRANSFORMER|TRANSFORMATOR/, 20, 30],
  ['Rectifier', /RECTIFIER|\bCHARGER\b/, 10, 15],
  ['Batere', /BATTERY|BATERAI|BATTERAI/, 10, 15],
  ['Exciter', /\bEXCITER\b|^EXCITATION SYSTEM\b/, 25, 40],
  ['Relay', /\bRELAY\b(?! PANEL)/, 9, 13.5],
  ['CPU Power Supply Module', /CPU POWER SUPPLY/, 5, 7.5],
  ['Power supply unit', /POWER SUPPLY|\bPSU\b|\bUPS\b/, 5, 7.5],
  ['DC/DC Converter', /DC ?[/-] ?DC|\bCONVERTER\b/, 5, 7.5],
  ['CPU Card', /\bCPU\b/, 10, 15],
  ['Ethernet Card', /ETHERNET/, 10, 15],
  ['ControlNet adapter', /CONTROLNET/, 10, 15],
  ['AI/AO Module', /ANALOG (?:INPUT|OUTPUT)|\bAI\/AO\b/, 10, 15],
  ['DI/DO Module', /DIGITAL (?:INPUT|OUTPUT)|\bDI\/DO\b/, 10, 15],
  ['System I/O Card', /\bI\/O\b/, 10, 15],
  ['Door Fan', /DOOR FAN/, 3, 5],
  ['Temperature calibrator', /CALIBRATOR/, 10, 15],
  ['Fuse', /^FUSE\b/, 3, 5],
  ['OPS/ACS (PC Hard disk)', /\bOPS\b|\bACS\b|HARD ?DISK|COMPUTER/, 3, 5],
  ['Monitor', /\bMONITOR\b|\bLCD\b|\bCRT\b/, 3, 5],
  ['Mouse', /\bMOUSE\b/, 3, 5],
  ['HUB', /\bHUB\b/, 5, 7.5],
  ['OPKB', /\bOPKB\b/, 5, 7.5],
  ['Compact Flash', /COMPACT ?FLASH/, 5, 7.5],
  ['Transmitter', /TRANSMITTER/, 7.5, 10],
  ['Sensor', /\bSENSOR\b/, 7.5, 10],
  ['Electronic Field Instrument', /FIELD INSTRUMENT/, 7.5, 10],
  ['Generator (Non winding parts)', /^GENERATOR(?: FRAME| BRAKE| BEARING| SHAFT|$)/, 25, 40],
];
// Descriptions that describe something attached to, housing or serving the equipment, not the equipment itself.
const notEquipment = /^(?:CONTROL|GROUNDING|PIPING|MEASURING|MEASUREMENT|DUCTING|CUBICLE|PANEL|CRANE|FIRE|OIL|AIR COOLER|STRUCTURE|CABLE|SUPPORT|EXHAUST|SWITCHGEAR)\b|\bFOR (?:STORING|CCTV)|MECHANICAL PROTECTION|CONTROL, MEASURING|CONTROL BOX|\bROOM\b|VIBRATION|STRUCTURE|TURBIN/;
export function equipmentOf(description) {
  const desc = String(description || '').replace(/ /g, ' ').toUpperCase()
    .replace(/^\s*[\(\[]\s*(?:ASSET|COMPONENT)\s*[\)\]]\s*/, '').replace(/^MNJU TA \d+\s+/, '').replace(/\s+/g, ' ').trim();
  if (notEquipment.test(desc)) return null;
  const rule = lifetimeRules.find(([, pattern]) => pattern.test(desc));
  return rule && rule[0] !== 'skip' ? {label:rule[0], tua:rule[2], sangatTua:rule[3]} : null;
}

// Matriks Kondisi: Asset Wellness reachable for an age class and spare-part availability, over every Kondisi Teknis
// (SB, B, N). Kondisi Teknis is decided by people, so an asset is only flagged when no condition fits its Last Wellness.
// Muda is left out: the matrix does not define every condition for it.
const possible = {
  ST: {'Ada': ['MERAH', 'HIJAU'], 'Tidak Ada': ['MERAH', 'KUNING']},
  T: {'Ada': ['MERAH', 'KUNING', 'HIJAU'], 'Tidak Ada': ['MERAH', 'KUNING']},
};
export const ageClassLabel = {ST: 'Sangat Tua', T: 'Tua', M: 'Muda'};

export function matrixCheck({description, ageYears, spare, wellness}) {
  const equipment = equipmentOf(description);
  if (!equipment || ageYears == null) return null;
  const ageClass = ageYears > equipment.sangatTua ? 'ST' : ageYears >= equipment.tua ? 'T' : 'M';
  const spareKey = /tidak/i.test(spare || '') ? 'Tidak Ada' : /\bada\b/i.test(spare || '') ? 'Ada' : '';
  const allowed = possible[ageClass]?.[spareKey] || null;
  return {equipment, ageClass, spare:spareKey, allowed, mismatch:Boolean(allowed && wellness && !allowed.includes(wellness))};
}

// Matriks Kondisi row for one Kondisi Teknis (SB, B, N); undefined where the matrix has no row.
export const conditions = [['SB', 'Sangat Buruk'], ['B', 'Buruk'], ['N', 'Normal']];
export function matrixOutcome(ageClass, condition, spare) {
  if (condition === 'SB') return 'MERAH';
  if (ageClass === 'ST') return condition === 'B' ? 'MERAH' : spare === 'Ada' ? 'HIJAU' : 'KUNING';
  if (ageClass === 'T') return condition === 'B' ? 'KUNING' : spare === 'Ada' ? 'HIJAU' : 'KUNING';
  if (condition === 'B') return spare === 'Tidak Ada' ? 'KUNING' : undefined;
  return spare === 'Ada' ? 'HIJAU' : undefined;
}
