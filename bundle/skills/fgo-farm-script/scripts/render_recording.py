#!/usr/bin/env python3
"""Render the existing timestamped screen-video frames in original wall-clock time, silent."""
import argparse,json,bisect,math
from pathlib import Path
from PIL import Image
def main():
 p=argparse.ArgumentParser();p.add_argument('recording',type=Path);p.add_argument('output',type=Path);p.add_argument('--fps',type=int,default=10);a=p.parse_args()
 import av
 ts=json.loads((a.recording/'times.json').read_text());paths=sorted(a.recording.glob('*.jpg'))
 assert len(ts)==len(paths)>=2 and all(x<y for x,y in zip(ts,ts[1:])), 'frame timestamps invalid'
 rel=[(n-ts[0])/1e9 for n in ts];first=Image.open(paths[0]);w,h=first.size
 with av.open(str(a.output),'w',options={'movflags':'+faststart'}) as out:
  st=out.add_stream('libx264',rate=a.fps);st.width=w;st.height=h;st.pix_fmt='yuv420p';st.options={'crf':'22','preset':'fast'}
  prev=-1;im=None
  for n in range(math.ceil(rel[-1]*a.fps)+1):
   i=min(len(paths)-1,max(0,bisect.bisect_right(rel,n/a.fps)-1))
   if i!=prev:im=Image.open(paths[i]).convert('RGB');prev=i
   f=av.VideoFrame.from_image(im);f.pts=n
   for pk in st.encode(f):out.mux(pk)
  for pk in st.encode():out.mux(pk)
 with av.open(str(a.output)) as f:
  v=f.streams.video[0];print(json.dumps({'frames':len(ts),'source_seconds':rel[-1],'render_seconds':f.duration/1e6,'width':v.width,'height':v.height,'audio_streams':len(f.streams.audio)},ensure_ascii=False))
if __name__=='__main__':main()
