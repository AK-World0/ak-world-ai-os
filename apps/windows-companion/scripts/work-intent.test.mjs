import assert from 'node:assert/strict';
import test from 'node:test';
import {confirmationIntent,reminderIntent,reviewIntent} from '../src/renderer/work-intent.mjs';
test('confirmation is bounded and cannot treat a different command as approval',()=>{
 assert.equal(confirmationIntent('haan confirm karo'),'confirm');assert.equal(confirmationIntent('cancel karo'),'cancel');
 assert.equal(confirmationIntent('yes open my banking app'),null);
});
test('relative reminder parses duration without rewriting task words or executing work',()=>{
 const now=Date.UTC(2026,9,15,10,0);
 const result=reminderIntent('ten minutes baad team ko report do yaad dilana',now);
 assert.equal(result.title,'team ko report do');assert.equal(result.due_at,new Date(now+600000).toISOString());
 const english=reminderIntent('remind me to call One team in 10 minutes',now);
 assert.equal(english.title,'call one team');
 const urdu=reminderIntent('۱۰ منٹ بعد رپورٹ یاد دلانا',now);
 assert.equal(urdu.title,'رپورٹ');assert.equal(urdu.due_at,result.due_at);
});
test('ambiguous tomorrow time asks for clarification instead of guessing AM or PM',()=>{
 const now=Date.UTC(2026,9,15,10,0);
 assert.ok(reminderIntent('remind me tomorrow at 9 to read report',now).error);
 assert.ok(reminderIntent('remind me to read report tomorrow morning at 9',now).due_at);
 assert.ok(reminderIntent('remind me in 0 minutes to read report',now).error);
});
test('review areas route only to the implemented operating-team profiles',()=>{
 assert.deepEqual(reviewIntent('project aur sales report do').reviews,['operations','sales_crm']);
 assert.equal(reviewIntent('open calculator'),null);
 assert.equal(reviewIntent('website traffic report do'),null);
});

test('conflicting and fractional reminder times ask for clarification instead of scheduling early',()=>{
 const now=Date.UTC(2026,9,15,10,0);
 for(const command of ['remind me in 1 hour 30 minutes to call','remind me tomorrow morning at 9pm to call','remind me tomorrow at 13pm to call','remind me tomorrow at 9:00 to call','remind me in -5 minutes to call','remind me in 1.5 hours to call','remind me tomorrow in 10 minutes to call'])assert.ok(reminderIntent(command,now).error,command);
 assert.equal(reminderIntent('calculator -5 minutes',now),null);
 assert.ok(reminderIntent('remind me tomorrow at 15:00 to call',now).due_at);
});
