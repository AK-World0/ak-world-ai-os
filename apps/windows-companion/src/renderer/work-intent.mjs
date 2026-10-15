export const ownerWords=value=>String(value||'').normalize('NFKC').toLowerCase().replace(/[^\p{L}\p{M}\p{N}\s:]/gu,' ').replace(/\s+/g,' ').trim();
export function confirmationIntent(value){
  const s=ownerWords(value);
  if(/^(?:haan(?: confirm(?: karo)?| kar do| karo)?|han|yes|confirm(?: karo)?|ji haan|run it|set karo|ہاں|جی ہاں|हाँ|हां|कर दो)$/.test(s))return 'confirm';
  if(/^(?:no|nahi|nahin|cancel|cancel karo|نہیں|منسوخ|नहीं|मत करो)$/.test(s))return 'cancel';
  return null;
}
export function reviewIntent(value){
  const s=ownerWords(value);
  if(!/(?:review|report|check|jaiza|جائزہ|رپورٹ|रिपोर्ट|जाँच)/u.test(s))return null;
  const reviews=[];
  if(/(?:project|operation|delay|پروجیکٹ|منصوب|آپریشن|परियोजना|प्रोजेक्ट)/u.test(s))reviews.push('operations');
  if(/(?:sales|crm|فروخت|سیلز|बिक्री|सेल्स)/u.test(s))reviews.push('sales_crm');
  if(/(?:lead|research evidence|لیڈ|लीड)/u.test(s))reviews.push('lead_research');
  if(/(?:inbox|calendar|meeting|ان باکس|کیلنڈر|میٹنگ|इनबॉक्स|कैलेंडर|मीटिंग)/u.test(s))reviews.push('email_calendar');
  if(/(?:daily|company|business|rozana|کمپنی|روزانہ|کاروبار|कंपनी|रोजाना)/u.test(s))reviews.push('daily_reporting');
  return reviews.length?{objective:String(value).trim().slice(0,2000),reviews}:null;
}
export function reminderIntent(value,now=Date.now()){
  let text=ownerWords(value);
  if(!/(?:remind me|yaad dila|yad dila|یاد دلا|یاد دلانا|याद दिला)/u.test(text))return null;
  if(/[−-]\s*\d+\s*(?:minutes?|hours?|days?|mins?|ghant|din)/iu.test(String(value))||/\d+[.,]\d+\s*(?:minutes?|hours?|days?|mins?|ghant|din)/iu.test(String(value)))return {error:'Reminder duration ko positive whole minutes/hours mein clear batayein.'};
  text=text.replace(/[۰-۹٠-٩०-९]/gu,c=>String(c.codePointAt(0)-(c>='۰'&&c<='۹'?0x6f0:c>='٠'&&c<='٩'?0x660:0x966)));
  const numbers={one:1,two:2,three:3,five:5,ten:10,fifteen:15,thirty:30,sixty:60,ek:1,do:2,teen:3,panch:5,das:10,pandra:15,tees:30,'ایک':1,'دو':2,'پانچ':5,'دس':10,'दस':10,'पांच':5};
  text=text.replace(/(^|\s)(one|two|three|five|ten|fifteen|thirty|sixty|ek|do|teen|panch|das|pandra|tees|ایک|دو|پانچ|دس|दस|पांच)(?=\s+(?:minutes?|mins?|minut|منٹ|मिनट|hours?|ghanta|ghante|گھنٹہ|گھنٹے|घंटा|घंटे|days?|din|دن|दिन|baje|بجے|बजे|am|pm))/gu,(_,space,word)=>space+numbers[word]);
  const relative=/(?:(?:in|after)\s+)?(\d+)\s*(minutes?|mins?|minut|منٹ|मिनट|hours?|ghanta|ghante|گھنٹہ|گھنٹے|घंटा|घंटे|days?|din|دن|दिन)(?:\s+(?:ke\s+)?(?:baad|بعد|बाद|में))?/u.exec(text);
  const durations=[...text.matchAll(/\d+\s*(?:minutes?|mins?|minut|منٹ|मिनट|hours?|ghanta|ghante|گھنٹہ|گھنٹے|घंटा|घंटे|days?|din|دن|दिन)/gu)];
  if(durations.length>1||(relative&&/(?:tomorrow|\bkal\b|کل|कल)/u.test(text)))return {error:'Ek exact reminder time batayein; multiple durations ya conflicting dates assume nahi karunga.'};
  let due,matched;
  if(relative){
    const count=Number(relative[1]);const unit=relative[2];
    const multiplier=/^(?:hour|ghant|گھنٹ|घंट)/u.test(unit)?3600000:/^(?:day|din|دن|दिन)/u.test(unit)?86400000:60000;
    if(!Number.isSafeInteger(count)||count<1||count*multiplier>365*86400000)return {error:'Choose a reminder between one minute and one year away.'};
    due=new Date(now+count*multiplier);matched=relative[0];
  }else{
    const tomorrow=/(?:tomorrow|kal|کل|कल)\s*(morning|afternoon|evening|night|subah|shaam|raat|صبح|شام|رات|सुबह|शाम|रात)?\s*(?:at\s*)?(\d{1,2})(?::(\d{2}))?\s*(am|pm)?\s*(?:baje|بجے|बजे)?/u.exec(text);
    if(!tomorrow)return {error:'Reminder ka exact waqt clear nahi. Minutes/hours baad, ya kal subah/shaam ka waqt batayein; dashboard par date bhi select kar sakte hain.'};
    let hour=Number(tomorrow[2]);const minute=Number(tomorrow[3]||0),part=tomorrow[1]||tomorrow[4]||'';
    if(hour>23||minute>59||(!part&&hour<=12))return {error:'Subah/shaam ya AM/PM clear batayein; waqt assume nahi karunga.'};
    const morning=/^(?:morning|subah|صبح|सुबह)$/.test(tomorrow[1]||'');
    const evening=/^(?:afternoon|evening|night|shaam|raat|شام|رات|शाम|रात)$/.test(tomorrow[1]||'');
    if((tomorrow[4]&&Number(tomorrow[2])>12)||(morning&&tomorrow[4]==='pm')||(evening&&tomorrow[4]==='am')||(morning&&hour>12))return {error:'Subah/shaam aur clock time match nahi karte; exact waqt dobara batayein.'};
    if(/^(?:pm|afternoon|evening|night|shaam|raat|شام|رات|शाम|रात)$/.test(part)&&hour<12)hour+=12;
    if(/^(?:am|morning|subah|صبح|सुबह)$/.test(part)&&hour===12)hour=0;
    due=new Date(now);due.setDate(due.getDate()+1);due.setHours(hour,minute,0,0);
    if(due.getHours()!==hour||due.getMinutes()!==minute)return {error:'Yeh local clock time timezone change par valid nahi; doosra waqt choose karein.'};
    matched=tomorrow[0];
  }
  const title=text.replace(matched,' ').replace(/(?:remind me(?: to)?|yaad dilana|yaad dila do|yaad dila|yad dilana|yad dila|یاد دلانا|یاد دلا دو|یاد دلا|याद दिलाना|याद दिला दो|याद दिला)/gu,' ').replace(/^\s*(?:mujhe|مجھے|मुझे|ki|کہ|कि)\s+/u,'').replace(/\s+/g,' ').trim();
  if(!title)return {error:'Kis task ki reminder chahiye? Task bhi batayein.'};
  return {title:title.slice(0,220),due_at:due.toISOString(),timezone:Intl.DateTimeFormat().resolvedOptions().timeZone};
}

export function busyIntent(value,now=Date.now()){
 const s=ownerWords(value);
 if(/^(?:resume proactive speech|resume notifications|quiet mode off|busy mode off|normal mode|خاموشی ختم|फिर बोलो)$/.test(s))return {until:0};
 if(!/(?:i am busy|i m busy|busy hoon|busy hun|abhi masroof|quiet mode|chup raho|میں مصروف|خاموش رہو|میں مصروف ہوں|मैं व्यस्त|चुप रहो)/u.test(s))return null;
 const normalized=s.replace(/[۰-۹٠-٩०-९]/gu,c=>String(c.codePointAt(0)-(c>='۰'&&c<='۹'?0x6f0:c>='٠'&&c<='٩'?0x660:0x966)))
  .replace(/\b(one|two|three|four|five|ten|fifteen|thirty|ek|do|teen|das|pandra|tees)\b(?=\s+(?:minutes?|mins?|minut|hours?|ghanta|ghante))/g,w=>({one:1,two:2,three:3,four:4,five:5,ten:10,fifteen:15,thirty:30,ek:1,do:2,teen:3,das:10,pandra:15,tees:30})[w]);
 const durations=[...normalized.matchAll(/(\d+)\s*(minutes?|mins?|minut|منٹ|मिनट|hours?|ghanta|ghante|گھنٹہ|گھنٹے|घंटा|घंटे)/gu)];
 if(durations.length>1||/[−-]\s*\d/.test(String(value))||/\d+[.,]\d/.test(String(value)))return {error:'Quiet mode ka ek exact waqt whole minutes ya hours mein batayein.'};
 if(!durations.length&&/(?:minutes?|mins?|minut|منٹ|मिनट|hours?|ghant|گھنٹ|घंट|seconds?|days?)/u.test(normalized))return {error:'Quiet mode ke liye minutes ya hours ka exact number batayein.'};
 const match=durations[0];
 const minutes=match?Number(match[1])*(/^(?:hour|ghant|گھنٹ|घंट)/u.test(match[2])?60:1):30;
 if(!Number.isSafeInteger(minutes)||minutes<1||minutes>240)return {error:'Temporary quiet mode ke liye 1 se 240 minutes choose karein.'};
 return {until:now+minutes*60000,minutes};
}
