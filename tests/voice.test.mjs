import assert from "node:assert/strict";
import {test} from "node:test";
import {bookingTool} from "../static/voice.js";

test("voice can prepare a review, but cannot confirm or cancel it", async () => {
  const calls = [];
  const shown = [];
  const fixture = {id: "review-1", name: "Demo", slot: "2027-01-01T10:00:00Z"};
  const dispatch = (name, args) => bookingTool({name, arguments: JSON.stringify(args)},
    async (...call) => { calls.push(call); return fixture; },
    review => shown.push(review), () => true);
  assert.equal((await dispatch("review", fixture)).status, "review_ready");
  for (const name of ["confirm", "cancel"]) assert.ok((await dispatch(name, fixture)).error);
  assert.deepEqual(calls, [["review", {slot: fixture.slot, name: fixture.name}]]);
  assert.deepEqual(shown, [fixture]);
});
