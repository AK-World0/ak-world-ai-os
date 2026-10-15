// Presentation cues describe an answer's style, never the owner's mental state or literal AI feelings.
export function conversationTone(text){
 const s=String(text||'').toLowerCase();
 if(/(?:congratulat|well done|mubarak|مبارک|बधाई|शुभकामना)/u.test(s))return 'celebrate';
 if(/(?:could not|couldn.t|failed|not confirmed|verify nahi|tasdeeq nahi|مسئلہ|تصدیق نہیں|नाकाम|समस्या)/u.test(s))return 'concern';
 if(/(?:take your time|no rush|araam|aaraam|آرام|سکون|आराम)/u.test(s))return 'calm';
 return 'neutral';
}
export function expressionWeights(tone){
 switch(tone){
  case 'celebrate':return {happy:.28,sad:0,relaxed:.06};
  case 'concern':return {happy:0,sad:.14,relaxed:.08};
  case 'calm':return {happy:.06,sad:0,relaxed:.25};
  default:return {happy:0,sad:0,relaxed:0};
 }
}
