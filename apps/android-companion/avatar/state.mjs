export function avatarState(value = {}) {
  return {
    family: ['female','male','robot'].includes(value.family) ? value.family : 'female',
    state: ['idle','listening','thinking','speaking','interrupted','greeting'].includes(value.state) ? value.state : 'idle',
    scale: Number.isFinite(value.scale) ? Math.max(55, Math.min(180,value.scale)) : 100,
    level: Number.isFinite(value.level) ? Math.max(0, Math.min(1,value.level)) : 0,
    viseme: value.viseme && typeof value.viseme==='object' ? Object.fromEntries(['aa','ih','ou','ee','oh'].map(k=>[k,Number.isFinite(value.viseme[k])?Math.max(0,Math.min(1,value.viseme[k])):0])) : null,
    movement: ['subtle','normal','expressive'].includes(value.movement)?value.movement:'normal',
  };
}
