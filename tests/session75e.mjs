import test from 'node:test';
import assert from 'node:assert/strict';
import {get} from '../web/app/data.ts';

test('retry a temporary refusal, never retry bad parameters or navigation',async t=>{
  let calls=0;
  const mock=t.mock.method(globalThis,'fetch',async()=> ++calls===1
    ? new Response(null,{status:429,headers:{'Retry-After':'1'}})
    : Response.json({ok:true}));
  assert.deepEqual(await get('/map/view'),{ok:true});
  assert.equal(calls,2);
  mock.mock.mockImplementation(async()=>new Response(null,{status:422}));
  await assert.rejects(get('/search'),/422/);
  const c=new AbortController();
  mock.mock.mockImplementation(async()=>new Response(null,{status:503}));
  const request=get('/stats',c.signal);
  setTimeout(()=>c.abort(),10);
  await assert.rejects(request,{name:'AbortError'});
  assert.equal(mock.mock.callCount(),4);
});
