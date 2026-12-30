import test from 'node:test';
import assert from 'node:assert/strict';

const model = await import('../model.mjs').catch(() => ({}));
test('LANL time is shown as an elapsed duration, never as a calendar date', () => {
  assert.equal(model.timeLabel?.(90061, 'lanl_elapsed_seconds'), 'Day 2 · 01:01:01');
  assert.equal(model.timeLabel?.(0, 'lanl_elapsed_seconds'), 'Day 1 · 00:00:00');
});
test('route IDs may contain URL delimiters; unknown or malformed routes stay recoverable', () => {
  assert.deepEqual(model.route?.('#/assets/H%2F001'), {page:'assets',id:'H/001'});
  assert.deepEqual(model.route?.('#/assets/%'), {page:'missing',id:''});
  assert.deepEqual(model.route?.(''), {page:'overview',id:''});
});
test('filtered map contains only real directed connections and their endpoints', () => {
  const links = [{source:'A',destination:'B',event_count:3,alert_count:0},
    {source:'C',destination:'A',event_count:1,alert_count:1}];
  const hosts = ['A','B','C'].map(id=>({id}));
  const map = model.network?.(hosts,links,'alerts');
  assert.deepEqual(map?.nodes.map(n=>n.id).sort(), ['A','C']);
  assert.deepEqual(map?.edges.map(e=>[e.source,e.destination]), [['C','A']]);
});
test('review payload preserves original revision and rejects empty notes', () => {
  assert.throws(()=>model.reviewPayload({status:'closed',note:'   ',assignee:''},3), /note/i);
  assert.deepEqual(model.reviewPayload?.({status:'in_review',note:'  Investigating  ',assignee:' JT '},3),
    {status:'in_review',note:'Investigating',assignee:'JT',expected_revision:3});
});
test('intake-only acknowledgments keep the existing graph scope and explain why', () => {
  for (const receipt of [{status:'unscored',visible_in_workspace:false},{status:'quarantined'}]) {
    const notice=model.intakeNotice?.({...receipt,reason:'Not projected'});
    assert.equal(notice?.visible,false);
    assert.match(notice?.message || '',/intake only.*Not projected/);
  }
});
test('unscored but projected observations do not claim a score or a new alert', () => {
  const notice=model.intakeNotice?.({status:'unscored',visible_in_workspace:true,alert_ids:[]});
  assert.equal(notice?.visible,true);
  assert.match(notice?.message || '',/without a detector score.*No new alert/);
});
