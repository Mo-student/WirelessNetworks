// Payload formatter voor The Things Network (Applications > Payload formatters > Uplink > Custom Javascript).
// Uitbreiding van de decoder van het team: 4 bytes (de Pi) blijft werken, 8 bytes geeft ook field3 en field4.
//   bytes 0-1  bodemvocht x100 (%)    -> field1
//   bytes 2-3  licht (lux)            -> field2
//   bytes 4-5  temperatuur x100 (C)   -> field3   (int16, kan negatief zijn)
//   bytes 6-7  luchtdruk x10 (hPa)    -> field4
// 0xFFFF (of 0x7FFF bij temperatuur) betekent "deze sensor is er niet": dat veld wordt overgeslagen.
function decodeUplink(input) {
  var b = input.bytes;
  if (b.length < 4) return { errors: ["expected 4 or 8 bytes, got " + b.length] };
  var data = {};
  var vocht = (b[0] << 8) | b[1];
  var lux = (b[2] << 8) | b[3];
  if (vocht !== 0xffff) data.field1 = vocht / 100;
  if (lux !== 0xffff) data.field2 = lux;
  if (b.length >= 8) {
    var temp = (b[4] << 8) | b[5];
    var druk = (b[6] << 8) | b[7];
    if (temp !== 0x7fff) data.field3 = (temp > 0x7fff ? temp - 0x10000 : temp) / 100;
    if (druk !== 0xffff) data.field4 = druk / 10;
  }
  return { data: data };
}
