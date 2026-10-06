/*
Thrown weapons (Projectiles.cpp)

Weapons whose _RES.TXT entry has  type = 'grenade'  or  type = 'knife'  throw an object instead of
firing a ray. The object flies with gravity and is traced against the terrain, the scenery and the
dinosaurs every frame, so it can not tunnel through them.

  net      catches the nearest dinosaur within "radius" of where it lands and holds it ("fuse" ms), then
           the ship takes it away alive for a bonus.
  grenade  bounces; blows up after "fuse" ms or when it touches a dinosaur. Everything within "radius"
           takes "power" damage at the centre, less towards the edge. The hunter is not hurt.
  knife    wounds the dinosaur it hits (a hit on the head kills outright) or sticks in the ground.

The thrown object is drawn with the weapon's own model (scaled by "pscale"), see
RenderProjectilesPost() in renderd3d.cpp.
*/

#include "Hunt.h"

#define partBlood   1
#define partWater   2
#define partGround  3

#define PROJ_GRAVITY   0.0009f    // units/ms^2
#define PROJ_STUCK     8000       // ms a knife stays in the ground
#define PROJ_REST      0.06f      // a grenade slower than this stops
#define DEFAULT_SPEED  1.5f
#define DEFAULT_FUSE   2500
#define DEFAULT_RADIUS (3.5f * 256.f)


static void RemoveProj(int i)
{
  memmove(&Proj[i], &Proj[i+1], (ProjCount - i - 1) * sizeof(TProj));
  ProjCount--;
}


void Proj_Reset()
{
  ProjCount = 0;
}


void Proj_Throw(int weapon)
{
  if (weapon < 0 || weapon >= MAX_WEAPONS) return;
  TWeapInfo *wi = &WeapInfo[weapon];
  if (wi->Type == WT_BULLET) return;

  if (ProjCount >= MAX_PROJ) RemoveProj(0);   // the oldest goes
  TProj *p = &Proj[ProjCount++];
  ZeroMemory(p, sizeof(TProj));

  float ca = (float)cos(PlayerAlpha), sa = (float)sin(PlayerAlpha);
  float cb = (float)cos(PlayerBeta),  sb = (float)sin(PlayerBeta);
  Vector3d dir;
  dir.x =  sa * cb;
  dir.y = -sb;
  dir.z = -ca * cb;

  float speed = wi->Speed > 0.f ? wi->Speed : DEFAULT_SPEED;
  p->type   = wi->Type;
  p->weapon = weapon;
  p->pos.x  = PlayerX + dir.x * 70.f;
  p->pos.y  = PlayerY + HeadY - 20.f + dir.y * 70.f;
  p->pos.z  = PlayerZ + dir.z * 70.f;
  p->vel.x  = dir.x * speed;
  p->vel.y  = dir.y * speed + (wi->Type == WT_GRENADE ? speed * 0.10f : 0.f);   // lobbed
  p->vel.z  = dir.z * speed;
  p->fuse   = wi->Fuse > 0 ? wi->Fuse : DEFAULT_FUSE;
  p->yaw    = FindVectorAlpha(dir.x, dir.z);
}


static void Explode(TProj *p)
{
  TWeapInfo *wi = &WeapInfo[p->weapon];
  float R = wi->Radius > 0.f ? wi->Radius : DEFAULT_RADIUS;

  AddElements(p->pos.x, p->pos.y, p->pos.z, partGround, 30);
  AddElements(p->pos.x, p->pos.y + 40.f, p->pos.z, partGround, 30);

  TCharacterInfo &ci = Weapon.chinfo[p->weapon];
  if (ci.mptr && ci.SoundFX[1].lpData)
    AddVoice3d(ci.SoundFX[1].length, ci.SoundFX[1].lpData, p->pos.x, p->pos.y, p->pos.z);

  Vector3d at = p->pos;
  MakeNoise(at, ctViewR * 200.f * (wi->Loud > 0.f ? wi->Loud : 1.f));

  for (int c=0; c<ChCount; c++) {
    TCharacter *cptr = &Characters[c];
    if (!cptr->Health || !cptr->CType) continue;      // CType 0 is the hunter
    float dx = cptr->pos.x - p->pos.x;
    float dy = cptr->pos.y + 120.f * cptr->scale - p->pos.y;
    float dz = cptr->pos.z - p->pos.z;
    float d = (float)sqrt(dx*dx + dy*dy + dz*dz);
    if (d >= R) continue;
    AddElements(cptr->pos.x, cptr->pos.y + 120.f * cptr->scale, cptr->pos.z, partBlood, 10);
    DamageCharacter(c, wi->Power * (1.f - d / R) * Suit_DamageMul(), FALSE);
  }
}


// A net lands: catches the dinosaur it hit, or else the nearest huntable one within reach
static void Net_Catch(TProj *p, int target)
{
  TWeapInfo *wi = &WeapInfo[p->weapon];
  float R = wi->Radius > 0.f ? wi->Radius : 2.5f * 256.f;

  if (target < 0 || target >= ChCount || !Characters[target].Health || Characters[target].AI < 10 ||
      Characters[target].NetTime || Characters[target].Captured) {
    target = -1;
    float best = R;
    for (int c=0; c<ChCount; c++) {
      TCharacter *cptr = &Characters[c];
      if (!cptr->Health || !cptr->CType || cptr->AI < 10 || cptr->NetTime || cptr->Captured) continue;
      float dx = cptr->pos.x - p->pos.x;
      float dy = cptr->pos.y + 120.f * cptr->scale - p->pos.y;
      float dz = cptr->pos.z - p->pos.z;
      float d = (float)sqrt(dx*dx + dy*dy + dz*dz);
      if (d < best) { best = d; target = c; }
    }
  }

  if (target < 0) { AddMessage("The net missed"); return; }

  TCharacter *cptr = &Characters[target];
  cptr->NetTime = wi->Fuse > 0 ? wi->Fuse : 4000;
  cptr->State = 0;
  AddElements(cptr->pos.x, cptr->pos.y + 120.f * cptr->scale, cptr->pos.z, partGround, 12);
  char t[96];
  wsprintf(t, "Net hit: %s", DinoInfo[cptr->CType].Name);
  AddMessage(t);
}


// The net held long enough: the dinosaur is captured alive, the ship comes for it
void Net_Captured(int cindex)
{
  if (cindex < 0 || cindex >= ChCount) return;
  TCharacter *cptr = &Characters[cindex];
  if (!cptr->Health || cptr->Captured) return;
  cptr->Captured = 1;

  float score = (float)DinoInfo[cptr->CType].BaseScore;
  TrophyRoom.Last.success++;
  if (TrophyRoom.Last.success > 1) score *= (1.f + TrophyRoom.Last.success / 10.f);
  if (!(TargetDino & (1<<cptr->AI))) score /= 2.f;
  if (DinoInfo[cptr->CType].FixedScore > 0) score = (float)DinoInfo[cptr->CType].FixedScore;
  score *= 1.5f;                                   // alive is worth more
  TrophyRoom.Score += (int)score;

  char t[96];
  wsprintf(t, "Captured: %s", DinoInfo[cptr->CType].Name);
  AddMessage(t);
  PrintLog("Captured: "); PrintLog(DinoInfo[cptr->CType].Name); PrintLog("\n");
  QueueShipPickup(cindex);
}


// Ground slope under a point, as a unit normal
static Vector3d GroundNormal(float x, float z)
{
  const float s = 32.f;
  Vector3d n;
  n.x = GetLandH(x - s, z) - GetLandH(x + s, z);
  n.y = 2.f * s;
  n.z = GetLandH(x, z - s) - GetLandH(x, z + s);
  float l = (float)sqrt(n.x*n.x + n.y*n.y + n.z*n.z);
  n.x /= l; n.y /= l; n.z /= l;
  return n;
}


void Proj_Update()
{
  if (TrophyMode) { ProjCount = 0; return; }
  float dt = (float)min(TimeDt, 50);

  for (int i=0; i<ProjCount; ) {
    TProj *p = &Proj[i];
    TWeapInfo *wi = &WeapInfo[p->weapon];
    p->age += TimeDt;
    BOOL kill = FALSE;

    if (p->type == WT_GRENADE && p->age >= p->fuse) {
      Explode(p);
      RemoveProj(i);
      continue;
    }

    if (p->state == 1) {                       // at rest
      if (p->type == WT_KNIFE && p->age > PROJ_STUCK) kill = TRUE;
    } else {
      p->vel.y -= PROJ_GRAVITY * dt;
      float tx = p->pos.x + p->vel.x * dt;
      float ty = p->pos.y + p->vel.y * dt;
      float tz = p->pos.z + p->vel.z * dt;
      float bx = tx, by = ty, bz = tz;         // TraceShot moves this to the hit point, hit or not

      int sres = TraceShot(p->pos.x, p->pos.y, p->pos.z, bx, by, bz);
      if (sres == -1) {
        p->pos.x = tx; p->pos.y = ty; p->pos.z = tz;
        if (p->type == WT_GRENADE || p->type == WT_NET) p->spin += dt * 0.004f;
      } else {
        BOOL head = (sres & 0xFF00) && Characters[ShotDino].Health;
        int code = sres & 0xFF;
        p->pos.x = bx; p->pos.y = by; p->pos.z = bz;

        if (p->type == WT_NET) {
          if (code != tresWater) Net_Catch(p, code == tresChar ? ShotDino : -1);
          RemoveProj(i);
          continue;
        }

        if (code == tresChar) {
          if (p->type == WT_GRENADE) { Explode(p); RemoveProj(i); continue; }
          AddElements(bx, by, bz, partBlood, 4 + (int)(wi->Power * 4));
          DamageCharacter(ShotDino, wi->Power * Suit_DamageMul(), head);
          kill = TRUE;
        }
        else if (code == tresWater) {
          AddElements(bx, by, bz, partWater, 6);
          AddWCircle(bx, bz, 1.2f);
          kill = TRUE;                           // a grenade sinks without going off
        }
        else if (p->type == WT_KNIFE) {
          AddElements(bx, by, bz, partGround, 4);
          p->vel.x = p->vel.y = p->vel.z = 0.f;
          p->state = 1;
          p->age = 0;
        }
        else {                                   // grenade on ground or scenery: bounce
          Vector3d n;
          if (code == tresGround) n = GroundNormal(bx, bz);
          else {                                 // scenery: bounce back against the flight direction
            float l = (float)sqrt(p->vel.x*p->vel.x + p->vel.y*p->vel.y + p->vel.z*p->vel.z);
            if (l < 0.0001f) l = 1.f;
            n.x = -p->vel.x / l; n.y = -p->vel.y / l; n.z = -p->vel.z / l;
          }
          float vn = p->vel.x*n.x + p->vel.y*n.y + p->vel.z*n.z;
          if (vn < 0.f) {
            p->vel.x -= 1.35f * vn * n.x;
            p->vel.y -= 1.35f * vn * n.y;
            p->vel.z -= 1.35f * vn * n.z;
            p->vel.x *= 0.75f; p->vel.z *= 0.75f;
          }
          p->pos.x += n.x * 6.f; p->pos.y += n.y * 6.f; p->pos.z += n.z * 6.f;
          float sp = (float)sqrt(p->vel.x*p->vel.x + p->vel.y*p->vel.y + p->vel.z*p->vel.z);
          if (sp < PROJ_REST) { p->vel.x = p->vel.y = p->vel.z = 0.f; p->state = 1; }
        }
      }

      // never under the terrain, whatever the trace said
      float h = GetLandUpH(p->pos.x, p->pos.z);
      if (!kill && p->pos.y < h) {
        if (p->type == WT_KNIFE) { p->pos.y = h; p->vel.x = p->vel.y = p->vel.z = 0.f; p->state = 1; p->age = 0; }
        else { p->pos.y = h + 4.f; if (p->vel.y < 0.f) p->vel.y = -p->vel.y * 0.3f; }
      }
    }

    if (kill) RemoveProj(i); else i++;
  }
}
