import test from 'node:test';
import assert from 'node:assert/strict';
import {chronology, guidedCases, investigationEntry, investigationView} from '../investigation.mjs';

const archive = {origin:'LANL replay', alerts:[{id:'12428700',origin:'LANL replay'}]};
test('archived shortcuts use the current source and the cases present in its inbox', () => {
  assert.deepEqual(guidedCases(archive), ['12428700']);
  for (const workspace of [{...archive, mode:'pilot'}, {...archive, origin:'Local intake'},
    {...archive, alerts:[]}, {...archive, alerts:[{id:'13438830',origin:'Local intake'}]}]) {
    assert.equal(investigationEntry(workspace), '');
    const page = investigationView({workspace, id:'13438830', detail:null});
    assert.match(page, /unavailable in the selected source/);
    assert.doesNotMatch(page, /Open full case/);
  }
});

test('missing referenced evidence yields an incomplete record rather than a gap claim', () => {
  const result = chronology({events:[{id:'trigger'}],sequence_context:{
    trigger_event_id:'trigger', predecessor_event_ids:['missing']
  }});
  assert.match(result, /chronology is incomplete/);
  assert.doesNotMatch(result, /No qualifying predecessor/);
});
