// Precise, code-native action pictograms. Do not trace or process raster artwork.
// Palette and rounded geometry match the generated room and lighting pictures.
const fs = require('node:fs');
const path = require('node:path');
const ivory = '#f1eee7';
const teal = '#7cbab3';
const destination = path.resolve(__dirname, '../ExpressServer/src/public/img/icons/v2');
const line = (d, color = ivory, width = 5) => `<path d="${d}" fill="none" stroke="${color}" stroke-width="${width}" stroke-linecap="round" stroke-linejoin="round"/>`;
const shape = (d, color = ivory) => `<path d="${d}" fill="${color}"/>`;
const rect = (x,y,w,h,r,color=ivory) => `<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="${r}" fill="${color}"/>`;
const circle = (x,y,r,color=ivory) => `<circle cx="${x}" cy="${y}" r="${r}" fill="${color}"/>`;
const play = shape('M49 24Q48 23 48 25V39Q48 41 50 40L60 33Q62 32 60 31Z',teal);
const speaker = shape('M9 25H18L32 15Q35 13 35 17V47Q35 51 32 49L18 39H9Q6 39 6 36V28Q6 25 9 25Z');
const plus = line('M44 32H58M51 25V39',teal,5.5);
const minus = line('M44 32H58',teal,5.5);
const frame = `<rect x="9" y="13" width="30" height="39" rx="3" fill="none" stroke="${ivory}" stroke-width="5"/>` + rect(6,9,36,8,4);
const up = line('M46 28L53 21L60 28M53 22V45',ivory,5.5);
const down = line('M46 38L53 45L60 38M53 21V44',ivory,5.5);
const sheer = line('M14 24H34M14 33H34',teal,6);
const blackout = rect(12,18,24,25,1,teal);
const linked = `<g fill="none" stroke="${ivory}" stroke-width="6"><rect x="9" y="27" width="28" height="18" rx="9" transform="rotate(-45 23 36)"/><rect x="23" y="13" width="28" height="18" rx="9" transform="rotate(-45 37 22)"/></g>`;
const unlinked = line('M24 29L15 38A8 8 0 0 0 26 49L35 40M29 24L38 15A8 8 0 0 1 49 26L40 35',ivory,6);
const icons = {
  'roller-up': frame+sheer+up,
  'roller-down': frame+sheer+down,
  'blackout-up': frame+blackout+up,
  'blackout-down': frame+blackout+down,
  'group-join': linked+line('M44 50H58M51 43V57',teal,5),
  'group-leave': unlinked+line('M44 50H58',teal,5),
  'volume-up': speaker+plus,
  'volume-down': speaker+minus,
  'tv-audio': `<rect x="6" y="12" width="36" height="30" rx="5" fill="none" stroke="${ivory}" stroke-width="5"/>`+line('M16 43L12 48M32 43L36 48',ivory,4)+shape('M43 34H48L57 28V50L48 44H43Q41 44 41 42V36Q41 34 43 34Z',teal)+line('M61 34Q65 39 61 44',ivory,3),
  'print-label': rect(18,14,28,11,3)+rect(8,21,48,26,7)+rect(15,32,34,8,4,teal)+shape('M20 37H44L47 55H17Z'),
  'favorite-boat': shape('M7 40H41L35 48H14Z')+shape('M10 36L23 14V36Z')+shape('M27 20L39 36H27Z',teal)+play,
  'favorite-dj': line('M9 34V29A14 14 0 0 1 37 29V34',ivory,6)+rect(6,30,9,17,3,teal)+rect(31,30,9,17,3,teal)+play,
  'favorite-leaf': shape('M10 46C3 24 14 12 40 13C42 35 30 48 10 46Z')+line('M12 43L33 23',teal,3.5)+play,
  'favorite-chill': line('M8 32H38M15 19L31 45M15 45L31 19',ivory,4.5)+circle(23,32,4,teal)+play,
  'favorite-orbit': `<circle cx="23" cy="31" r="13" fill="none" stroke="${ivory}" stroke-width="5"/><ellipse cx="23" cy="32" rx="20" ry="7" transform="rotate(-25 23 32)" fill="none" stroke="${ivory}" stroke-width="3.5"/>`+circle(38,23,4.5,teal)+play,
  'favorite-remix': circle(23,31,15)+circle(23,31,4,teal)+line('M39 15V32L33 41',ivory,3.5)+play,
};
fs.mkdirSync(destination,{recursive:true});
for(const [name,body] of Object.entries(icons)) {
  const svg=`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" width="64" height="64">${body}</svg>\n`;
  const file=path.join(destination,name+'.svg');
  if(process.argv.includes('--check')) {
    if(!fs.existsSync(file)||fs.readFileSync(file,'utf8')!==svg) throw new Error('Regenerate control icon: '+name);
  } else fs.writeFileSync(file,svg);
}
console.log(`${Object.keys(icons).length} action pictograms ${process.argv.includes('--check')?'verified':'generated'}.`);
