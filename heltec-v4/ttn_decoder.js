// Payload formatter voor The Things Network
// (End device > Payload formatters > Uplink > Custom Javascript formatter).
// Doet het omgekeerde van payload.py: 4 bytes -> twee velden voor het dashboard.
//   bytes 0-1  bodemvocht in %, maal 100   -> field1
//   bytes 2-3  licht in lux                -> field2
// 0xFFFF betekent "deze sensor gaf niets": dat veld wordt overgeslagen.
function decodeUplink(input) {
  var b = input.bytes;
  if (b.length < 4) return { errors: ["verwacht 4 bytes, kreeg " + b.length] };
  var data = {};
  var vocht = (b[0] << 8) | b[1];   // hoogste byte eerst (big-endian)
  var lux = (b[2] << 8) | b[3];
  if (vocht !== 0xffff) data.field1 = vocht / 100;
  if (lux !== 0xffff) data.field2 = lux;
  return { data: data };
}
