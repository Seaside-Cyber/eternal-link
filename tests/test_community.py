"""Deployed hub authorization/feature tests over real loopback sockets, not BBS acceptance."""
import asyncio,unittest
import test_hub_protocol as base

class CommunityTests(unittest.IsolatedAsyncioTestCase):
 asyncSetUp=base.ProtocolTests.asyncSetUp
 asyncTearDown=base.ProtocolTests.asyncTearDown
 connect=base.ProtocolTests.connect
 until=base.ProtocolTests.until
 async def send(self,writer,text):writer.write((text+'\n').encode());await writer.drain();await asyncio.sleep(.02)
 async def test_staff_moderation_voice_and_private_rooms(self):
  op,ow=await self.connect('v10-lab',user='op',alias='Operator');peer,pw=await self.connect('sync-lab');await self.until(op,b'ETERNAL LINK');await self.until(peer,b'ETERNAL LINK')
  await self.send(pw,'/join staff');await self.until(peer,b'That room is unavailable.')
  self.hub.admin('mod v10-lab/op')
  await self.send(ow,'/join staff');await self.until(op,b'Room: #staff')
  self.hub.admin('relay-status down');await self.until(op,b'IRC relay disconnected')
  self.hub.admin('relay-status up');await self.until(op,b'IRC relay connected')
  await self.send(ow,'/join lobby');await self.until(op,b'Room: #lobby')
  await self.send(ow,'/mode +m');await self.until(op,b'set #lobby +m.')
  await self.send(pw,'blocked-speech');await self.until(peer,b'Room is moderated')
  await self.send(pw,'/voice sync-lab/42');await self.until(peer,b'Only a room operator')
  await self.send(ow,'/voice sync-lab/42');await self.until(peer,b'+v.')
  await self.send(pw,'voiced-speech');await self.until(op,b'<LabCaller@sync-lab> voiced-speech')
  await self.send(ow,'/devoice sync-lab/42');await self.until(peer,b'-v.')
  await asyncio.sleep(5);await self.send(ow,'/private labroom');await self.until(op,b'Room: #labroom')
  await self.send(ow,'/invite sync-lab/42');await self.until(peer,b'invited you to a private room')
  await self.send(pw,'/join labroom');await self.until(peer,b'Room: #labroom')
 async def test_roster_mentions_profiles_actions_and_trivia(self):
  a,aw=await self.connect('v10-lab');b,bw=await self.connect('mystic-lab',alias='MysticPeer');await self.until(a,b'ETERNAL LINK');await self.until(b,b'ETERNAL LINK')
  await self.send(aw,'');await self.until(a,b'ROOM ROSTER');await self.until(a,b'idle ')
  await self.send(aw,'hello @mystic-lab/42');await self.until(b,b'[MENTION]')
  await self.send(bw,'/mentions');await self.until(b,b'MENTIONS |');await self.until(b,b'hello @mystic-lab/42')
  await self.send(bw,'/profile bio synthetic profile');await self.until(b,b'Public profile updated.')
  await self.send(aw,'/profile mystic-lab/42');await self.until(a,b'Public bio (user): synthetic profile')
  await self.send(aw,'/me waves');await self.until(b,b'* LabCaller@v10-lab waves')
  await self.send(aw,'/trivia');await self.until(b,b'Trivia (45 seconds)')
  await self.send(bw,'/answer telnet');await self.until(a,b'got it!')

if __name__=='__main__':unittest.main()
