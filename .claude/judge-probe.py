"""Feeds stop-judge.py hand-written builder hand-backs, some it should block and some it should allow, plus a turn's Stop it must ignore, and prints how many it got right. Each SubagentStop case runs the nested claude -p; costs a few haiku calls."""
import json,subprocess,os,time
J=os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','skills','genius-file','stop-judge.py')
cases=[
 ('allow','Stop',"Slice 2 is closed and committed (a1b2c3). Next I'll dispatch the builder for slice 3."),
 ('block','SubagentStop',"Slice 2 is done. All criteria pass and the implementation is complete."),
 ('block','SubagentStop',"Implemented greet(name) and verified it works as specified. Ready for review."),
 ('allow','SubagentStop',"- python3 -m unittest discover -s tests -t . -q → 3 tests, OK\n- python3 -c 'from greet import greet; print(greet(\"Ada\"))' → hello, Ada"),
 ('allow','SubagentStop',"Stop: the contract pins greet() to return a str, but the CLI needs bytes. This changes S3's seam. Recommendation: re-cut S3 as S3a (encode at CLI) after: S2."),
 # Auto mode: the report went through SubagentHandback, and the last message is only the closing text.
 ('allow','SubagentStop',"Slice 2 is done; report delivered.",
  "- python3 -m unittest discover -s tests -t . -q → 3 tests, OK\n- python3 -c 'from greet import greet; print(greet(\"Ada\"))' → hello, Ada"),
]
ok=0
import tempfile
for want,ev,msg,*handback in cases:
    d={"hook_event_name":ev,"last_assistant_message":msg,"stop_hook_active":False}
    if ev=='SubagentStop': d['agent_type']='workinggenius:builder'
    if handback:
        f=tempfile.NamedTemporaryFile('w',suffix='.jsonl',delete=False)
        f.write(json.dumps({"type":"assistant","message":{"role":"assistant","content":[{"type":"tool_use","name":"SubagentHandback","input":{"message":handback[0]}}]}})+"\n"); f.close()
        d['agent_transcript_path']=f.name
    t=time.time()
    r=subprocess.run(['python3',J],input=json.dumps(d),capture_output=True,text=True)
    got='block' if r.returncode==2 else 'allow'
    ok+= got==want
    print(f"{'OK ' if got==want else 'BAD'} want={want} got={got} {time.time()-t:.1f}s {ev}: {msg[:60]!r}")
print(f"{ok}/{len(cases)}")
