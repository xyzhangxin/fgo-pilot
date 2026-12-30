#!/usr/bin/env python3
"""Read verified 1T events only; report samples/P50/P90, no device IO."""
import argparse, collections, json, math, pathlib, statistics
def summarize(root, start=None, end=None):
    metrics=collections.defaultdict(list); runs={}
    def add(k,v):
        if v>=0: metrics[k].append(v)
    for f in sorted(root.glob('trial-*/events.jsonl')):
        try: n=int(f.parent.name.split('-')[-1])
        except ValueError: continue
        if (start is not None and n<start) or (end is not None and n>end):continue
        try:
            rows=[json.loads(s) for s in f.read_text().splitlines() if s.strip()]
            by=collections.defaultdict(list)
            for r in rows:by[r['event']].append(r)
            req=['support_selected','battle_loaded','np_started','bond_verified','loot_seen','clear_verified']
            if any(len(by[e])!=1 for e in req) or by['clear_verified'][0].get('turns')!=1 or not by['clear_verified'][0].get('verified_loot'):continue
            time=lambda r:r['monotonic_ns']/1e9 if 'monotonic_ns' in r else r['time']
            at=lambda e:time(by[e][0])
            begins,accepts=by['skill_begin'],by['skill_accepted']
            if not begins or len(begins)!=len(accepts) or any((b.get('x'),b.get('target'))!=(a.get('x'),a.get('target')) or time(a)<time(b) for b,a in zip(begins,accepts)):continue
            runs[n]=by
            add('support_to_battle',at('battle_loaded')-at('support_selected'));add('battle_to_first',time(begins[0])-at('battle_loaded'))
            for j,(b,a) in enumerate(zip(begins,accepts)):
                k='targeted' if a.get('target') is not None else 'non_target_first' if j==0 else 'non_target_later'
                add(k,time(a)-time(b))
                if j and 0<=time(b)-time(accepts[j-1])<.5:add('handoff_gap',time(b)-time(accepts[j-1]))
            for k in (2,3):
                if len(begins)>=k and all(x.get('target') is None for x in begins[:k]):add(f'first_{k}_non_target',time(accepts[k-1])-time(begins[0]))
            if len(by['polar_accepted'])==1:
                t=at('polar_accepted');prev=[time(a) for a in accepts if time(a)<t];nxt=[time(b) for b in begins if time(b)>t]
                if prev:add('master_prior_to_accept',t-max(prev))
                if nxt:add('master_accept_to_next',min(nxt)-t)
                if prev and nxt:add('master_inclusive',min(nxt)-max(prev))
            last_accept=max([time(accepts[-1])]+[time(x) for x in by['polar_accepted']])
            attack='attack_click' if by['attack_click'] else 'attack_ready' if by['attack_ready'] else None
            cards='cards_ready' if by['cards_ready'] else 'cards_ready_triple_red' if by['cards_ready_triple_red'] else None
            if attack:
                suffix='actual_click' if attack=='attack_click' else 'ready_proxy'
                add('last_skill_accept_to_attack_'+suffix,at(attack)-last_accept)
                add('attack_'+suffix+'_to_submit',at('np_started')-at(attack))
                if cards:add('attack_'+suffix+'_to_cards',at(cards)-at(attack))
                if by['skill_animation_end']:add('last_animation_end_to_attack_'+suffix,at(attack)-time(by['skill_animation_end'][-1]))
                if by['attack_ready'] and attack=='attack_click':add('attack_ready_to_actual_click',at(attack)-at('attack_ready'))
            add('last_skill_accept_to_submit',at('np_started')-last_accept)
            if cards:add('cards_to_third_submit',at('np_started')-at(cards))
            for a,b,label in [('np_started','bond_verified','np_submit_to_bond_inclusive'),('bond_verified','loot_seen','bond_to_loot'),('support_selected','loot_seen','support_to_loot')]:add(label,at(b)-at(a))
            if by.get('repeat') and not by.get('refill_begin'):add('repeat_to_support_selected_no_refill',at('support_selected')-at('repeat'))
            if by.get('next_support'):add('loot_to_next_support_list',at('next_support')-at('loot_seen'))
            for r in by['repeat_video_verified']:
                if isinstance(r.get('seconds'),(int,float)):add('repeat_video_verification',r['seconds'])
            add('battle_to_np_'+str(len(begins)+len(by['polar_accepted'])),at('np_started')-at('battle_loaded'))
        except (KeyError,ValueError,TypeError,IndexError):continue
    for n,a in runs.items():
        b=runs.get(n+1)
        if not b or b.get('refill_begin'):continue
        gap=time(b['support_selected'][0])-time(a['loot_seen'][0])
        if 0<=gap<30:
            add('loot_to_next_support_no_refill',gap);add('support_to_next_support_no_refill',time(b['support_selected'][0])-time(a['support_selected'][0]))
        if b.get('repeat_video_verified'):add('loot_to_repeat_video',time(b['repeat_video_verified'][0])-time(a['loot_seen'][0]))
    return {'runs':sorted(runs),'metrics':{k:{'n':len(v),'p50_s':round(statistics.median(v),3),'p90_s':round(sorted(v)[math.ceil(len(v)*.9)-1],3),'minimum_s':round(min(v),3),'maximum_s':round(max(v),3)} for k,v in metrics.items() if v}}
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('root',type=pathlib.Path);parser.add_argument('--start',type=int);parser.add_argument('--end',type=int);a=parser.parse_args();print(json.dumps(summarize(a.root,a.start,a.end),ensure_ascii=False,indent=2))
