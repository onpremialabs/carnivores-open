#include "Hunt.h"
#include "stdio.h"

/*
Dinosaur vs dinosaur fights: carnivores hunt herbivores.

 - Predators (Allosaurus, Velociraptor, Utahraptor, Spinosaurus, Ceratosaurus,
   T-Rex) pick the most vulnerable herbivore around, stalk it at walking pace
   and charge when close, bite it until it dies, then eat. Raptors hunt in
   packs, and hungry predators also feed on carcasses lying around.
 - Defenders (Ankylosaurus, Stegosaurus, Chasmosaurus) fight back when
   attacked and charge predators that come close or attack their herd.
 - Prey (Moschops, Gallimimus, Dimetrodon, Parasaurolophus) run away from
   every predator around; when one raises the alarm its herd runs too.

While a dinosaur is fighting, Combat_Animate() drives it instead of its species
AI. The player always has priority: as soon as a dinosaur notices the hunter
(State != 0) the fight is dropped and the regular AI takes over again.
Fights use their own hit points (CombatHP), so the player's weapons and the
health values in _res.txt are left as they are.

Species are matched by AI number. A species added through _res.txt with
"like = <ai>" fights like that AI unless it has its own entry here.
*/

//=== implemented in Characters.cpp ===//
void ProcessPrevPhase(TCharacter *cptr);
void ActivateCharacterFx(TCharacter *cptr);
void ThinkY_Beta_Gamma(TCharacter *cptr, float blook, float glook, float blim, float glim);
void LookForAWay(TCharacter *cptr, BOOL wc, BOOL mc);
void MoveCharacter(TCharacter *cptr, float dx, float dz, BOOL wc, BOOL mc);
void SetNewTargetPlace(TCharacter *cptr, float R);


static float ModelHeight(TCharacter *cptr);

#define ROLE_NONE      0
#define ROLE_PREDATOR  1
#define ROLE_DEFENDER  2
#define ROLE_PREY      3

#define HUNT_RANGE     (40.f * 256.f)   // predators look for prey this close
#define BLOOD_RANGE    (60.f * 256.f)   // ...and for prey wounded by the hunter this close
#define CARCASS_RANGE  (30.f * 256.f)   // hungry predators smell carcasses this close
#define CHARGE_RANGE   (10.f * 256.f)   // stalking predators charge from this close
#define DEFEND_RANGE   (12.f * 256.f)   // defenders charge predators this close
#define FLEE_RANGE     (20.f * 256.f)   // prey see a running predator this close
#define STALK_SEEN     0.5f             // ...and a stalking (walking) one this much closer
#define HERD_RANGE     (16.f * 256.f)   // herd mates hear an alarm this close
#define PACK_RANGE     (30.f * 256.f)   // pack mates join a hunt this close
#define ESCAPE_RANGE   (45.f * 256.f)   // the fight ends past this distance
#define RIVAL_RANGE    (45.f * 256.f)   // the Yeti and the T-Rex notice each other this close
#define MAX_CHASE_TIME (45 * 1000)
#define REGEN_TIME     (8 * 1000)
#define PREY_STAMINA   (6 * 1000)       // ms prey can run at full speed
#define PREY_TIRED_TIME 12000.f         // ms from full speed to exhausted


typedef struct _TCombatInfo {
  int   Role;
  int   HP;           // CombatHP when spawned
  int   Damage;       // CombatHP removed per attack
  int   AttackRate;   // ms between attacks
  float RunSpeed, WalkSpeed;
  int   RunPhase, WalkPhase,
        AttackPhase,  // -1 if the species has no attack animation
        EatPhase;     // -1 if the species does not eat its kills
  BOOL  Pack;         // hunts together with others of its species
  float BLook, GLook, BLim, GLim; // ThinkY_Beta_Gamma() values used by the species AI
  float HuntK;        // multiplies the distance at which a predator spots prey
  BOOL  Jumper, Ambush, Roar;   // Yeti / Indominus abilities (IceAge.cpp)
  float JumpH;
  float LeapMax;      // leaps at its prey from up to this far (Indominus), 0 = no leap attack
  BOOL  Heals, NearDeath, CallKin;   // see TIAProf
  BOOL  Grab;         // holds its prey in its jaws while it bites, so it cannot get away (T-Rex)
  float FleeMul;
  int   IdlePhase;
} TCombatInfo;

static BOOL FleeStep(TCharacter *cptr, TCombatInfo &ci);
static BOOL HeldStep(TCharacter *cptr);


static void SetCI(TCombatInfo &ci, int role, int hp, int dmg, int rate, float run, float walk,
                  int runph, int walkph, int atkph, int eatph, BOOL pack,
                  float blook, float glook, float blim, float glim)
{
  ci.Role = role;  ci.HP = hp;  ci.Damage = dmg;  ci.AttackRate = rate;
  ci.RunSpeed = run;  ci.WalkSpeed = walk;
  ci.RunPhase = runph;  ci.WalkPhase = walkph;
  ci.AttackPhase = atkph;  ci.EatPhase = eatph;
  ci.Pack = pack;
  ci.BLook = blook;  ci.GLook = glook;  ci.BLim = blim;  ci.GLim = glim;
  ci.HuntK = 1.f;
  ci.Jumper = ci.Ambush = ci.Roar = FALSE;
  ci.JumpH = 0.f;
  ci.LeapMax = 0.f;
  ci.Heals = ci.NearDeath = ci.CallKin = ci.Grab = FALSE;
  ci.FleeMul = 1.1f;
  ci.IdlePhase = walkph;
}


// Animation indices, speeds and terrain values match the species AIs in Characters.cpp
static TCombatInfo GetCombatInfoAI(int ai)
{
  TCombatInfo ci;
  switch (ai) {
  //                         Role           HP Dmg  Rate  Run    Walk    Run Wlk Atk Eat  Pack   BLook GLook BLim  GLim
  case AI_MOSH : SetCI(ci, ROLE_PREY,      3, 0,    0, 0.6f,  0.3f,    0, 1, -1, -1, FALSE,  64,  32, 0.7f, 0.4f); break;
  case AI_GALL : SetCI(ci, ROLE_PREY,      3, 0,    0, 0.9f,  0.32f,   0, 1, -1, -1, FALSE,  64,  32, 0.7f, 0.4f); break;
  case AI_DIMET: SetCI(ci, ROLE_PREY,      4, 0,    0, 0.6f,  0.3f,    1, 0, -1, -1, FALSE,  64,  32, 0.7f, 0.4f); break;
  case AI_PARA : SetCI(ci, ROLE_PREY,      6, 0,    0, 1.6f,  0.40f,   1, 0, -1, -1, FALSE, 128,  64, 0.6f, 0.4f); break;
  case AI_ANKY : SetCI(ci, ROLE_DEFENDER, 18, 3, 1800, 0.75f, 0.28f,   0, 1, -1, -1, FALSE, 128,  64, 0.6f, 0.4f); break;
  case AI_STEGO: SetCI(ci, ROLE_DEFENDER, 14, 2, 1800, 0.96f, 0.36f,   0, 1, -1, -1, FALSE, 128,  64, 0.6f, 0.4f); break;
  case AI_CHASM: SetCI(ci, ROLE_DEFENDER, 16, 3, 1500, 1.2f,  0.30f,   0, 1, -1, -1, FALSE, 128,  64, 0.6f, 0.3f); break;
  case AI_ALLO : SetCI(ci, ROLE_PREDATOR, 10, 2, 1000, 1.2f,  0.428f,  0, 1,  4,  6, FALSE,  64,  32, 0.5f, 0.4f); break;
  case AI_VELO : SetCI(ci, ROLE_PREDATOR,  6, 1,  800, 1.2f,  0.428f,  0, 1,  4,  6, TRUE,   48,  24, 0.5f, 0.4f); break;
  case AI_UTAH : SetCI(ci, ROLE_PREDATOR, 12, 2,  900, 1.2f,  0.428f,  0, 1,  4,  6, TRUE,   48,  24, 0.5f, 0.4f); break;
  case AI_SPINO: SetCI(ci, ROLE_PREDATOR, 22, 3, 1200, 1.6f,  0.70f,   0, 1,  5,  7, FALSE,  98,  84, 0.4f, 0.3f); break;
  case AI_CERAT: SetCI(ci, ROLE_PREDATOR, 16, 3, 1100, 2.2f,  0.75f,   1, 0, -1,  7, FALSE, 348, 324, 0.5f, 0.4f); break;
  case AI_TREX : SetCI(ci, ROLE_PREDATOR, 60, 4, 1400, 2.49f, 0.76f,   0, 1, -1,  9, FALSE, 348, 324, 0.5f, 0.4f); ci.Grab = TRUE; break;
  // flyers, the brachiosaurus and the hunter stay out of fights
  default      : SetCI(ci, ROLE_NONE,      0, 0,    0, 0.f,   0.f,     0, 0, -1, -1, FALSE,   0,   0, 0.f,  0.f ); break;
  }
  return ci;
}

// Carnivores Ice Age species, from their profile in IceAge.cpp
static TCombatInfo GetCombatInfoIceAge(int ai)
{
  TCombatInfo ci;
  const TIAProf *P = IA_GetProfile(ai);
  if (!P || P->CombatHP <= 0) {
    SetCI(ci, ROLE_NONE, 0, 0, 0, 0.f, 0.f, 0, 0, -1, -1, FALSE, 0, 0, 0.f, 0.f);
    return ci;
  }
  int role = (P->Mode == IA_HUNT) ? ROLE_PREDATOR : (P->Mode == IA_DEFEND ? ROLE_DEFENDER : ROLE_PREY);
  // Hunters and defenders strike with their jump or, failing that, their "hero" attack;
  // predators rest in an idle pose over a kill (no eating animation)
  int atk = (role == ROLE_PREY) ? -1 : (P->Jump != -1 ? P->Jump : P->Hero);
  int eat = (role == ROLE_PREDATOR) ? (P->Idle3 != -1 ? P->Idle3 : P->Idle2) : -1;
  SetCI(ci, role, P->CombatHP, P->Damage, P->AttackRate, P->RunSpeed, P->WalkSpeed,
        P->Run, P->Walk, atk, eat, P->Pack, P->BLook, P->GLook, P->BLim, P->GLim);
  ci.HuntK = P->HuntK;
  ci.Jumper = P->JumpH > 0.f;  ci.JumpH = P->JumpH;
  ci.Ambush = P->Ambush;  ci.Roar = P->Roar;
  ci.Grab = (ai == 23);                   // the T-Rex
  ci.LeapMax = P->LeapMax;
  ci.Heals = P->Heals;  ci.NearDeath = P->NearDeath;  ci.CallKin = P->CallKin;
  if (P->FleeMul > 0.f) ci.FleeMul = P->FleeMul;
  ci.IdlePhase = P->Idle1;
  if (P->Roar) ci.EatPhase = P->Hero;     // the Indominus tears its kills apart
  return ci;
}

// The species' own entry (e.g. the Utahraptor) or the one of the AI it behaves like
static TCombatInfo GetCombatInfo(TCharacter *cptr)
{
  if (IceAgeMode) return GetCombatInfoIceAge(cptr->AI);
  TCombatInfo ci = GetCombatInfoAI(DinoInfo[cptr->CType].AI);
  if (ci.Role == ROLE_NONE) ci = GetCombatInfoAI(cptr->AI);
  return ci;
}


static float CharacterRadius(TCharacter *cptr)
{
  float r = DinoInfo[cptr->CType].Radius;
  if (r <= 0.f) r = 200.f;
  return r * cptr->scale;
}

static float CharacterDistance(TCharacter *a, TCharacter *b)
{
  float dx = b->pos.x - a->pos.x;
  float dz = b->pos.z - a->pos.z;
  return (float)sqrt(dx*dx + dz*dz);
}

static BOOL IsOnWater(TCharacter *cptr)
{
  return GetLandUpH(cptr->pos.x, cptr->pos.z) - GetLandH(cptr->pos.x, cptr->pos.z) > 180 * cptr->scale;
}

static BOOL IsRunning(TCharacter *cptr)
{
  TCombatInfo ci = GetCombatInfo(cptr);
  return cptr->vspeed > ci.WalkSpeed * 1.3f;
}

// Only alive, active characters that are not busy with the player can join a fight
static BOOL CanFight(int index)
{
  if (index < 0 || index >= ChCount) return FALSE;
  TCharacter *cptr = &Characters[index];
  return cptr->Health && cptr->StateF != 0xFF && cptr->State == 0 && !cptr->NetTime && !cptr->Captured &&
         GetCombatInfo(cptr).Role != ROLE_NONE;
}

// A dead herbivore that the ship is not taking away
static BOOL IsCarcass(int index)
{
  if (index < 0 || index >= ChCount) return FALSE;
  TCharacter *cptr = &Characters[index];
  if (cptr->Health || cptr->StateF == 0xFF || !cptr->CType) return FALSE;  // CType 0 is the hunter
  if (GetCombatInfo(cptr).Role != ROLE_PREY && GetCombatInfo(cptr).Role != ROLE_DEFENDER) return FALSE;
  for (int t=0; t<ShipTask.tcount; t++)
    if (ShipTask.clist[t] == index) return FALSE;
  if (Ship.State && Ship.cindex == index) return FALSE;
  return TRUE;
}


void Combat_ResetCharacter(TCharacter *cptr)
{
  cptr->CombatTarget = -1;
  cptr->CombatHP     = GetCombatInfo(cptr).HP;
  cptr->CombatTime   = 0;
  cptr->AttackDelay  = 0;
  cptr->HuntDelay    = (10 + rRand(20)) * 1000; // give the player a moment before the first hunts
  if (GetCombatInfo(cptr).HuntK > 1.f) cptr->HuntDelay = (2 + rRand(4)) * 1000;  // the Yeti does not wait
  cptr->FeedTime     = 0;
  cptr->RegenTime    = REGEN_TIME;
  cptr->LeapTime = cptr->LeapDur = cptr->LeapCool = cptr->FleeTime = 0;
  cptr->HeldBy = -1;
}


void Combat_OnCharacterRemoved(int index)
{
  for (int c=0; c<ChCount; c++) {
    int &t = Characters[c].CombatTarget;
    if (t == index) t = ChCount;  // out of range, the fight is ended on the next update
    else if (t > index) t--;
    int &h = Characters[c].HeldBy;
    if (h == index) h = -1;
    else if (h > index) h--;
  }
}


static void EndCombat(TCharacter *cptr, BOOL resume_ai)
{
  TCombatInfo ci = GetCombatInfo(cptr);

  int prey = cptr->CombatTarget;
  if (prey >= 0 && prey < ChCount && Characters[prey].HeldBy == (int)(cptr - Characters)) Characters[prey].HeldBy = -1;   // lets go
  cptr->CombatTarget = -1;
  cptr->CombatTime   = 0;
  cptr->FeedTime     = 0;

  // The species AIs never leave their eat/attack phases on their own
  if (cptr->Phase == ci.EatPhase || cptr->Phase == ci.AttackPhase) {
    cptr->Phase = ci.WalkPhase;
    cptr->FTime = 0;
  }

  if (resume_ai) {
    cptr->State = 0;
    cptr->AfraidTime = 0;
    SetNewTargetPlace(cptr, 8048.f);
  }
}


static void Engage(int index, int target)
{
  TCharacter *cptr = &Characters[index];
  cptr->CombatTarget = target;
  cptr->CombatTime = 0;
  cptr->FeedTime   = 0;
  cptr->NoFindCnt  = 0;
}


static void LogEvent(TCharacter *a, char *what, TCharacter *b)
{
  char t[160];
  wsprintf(t, "Combat: %s %s %s\n", DinoInfo[a->CType].Name, what, DinoInfo[b->CType].Name);
  PrintLog(t);
}


// The Yeti and the T-Rex are enemies, and so are the Spinosaurus (31) and the Obsidiana (30): they fight
// whenever they meet (Ice Age data only)
static BOOL IsRival(TCharacter *a, TCharacter *b)
{
  if (!IceAgeMode) return FALSE;
  if ((a->AI == 19 && b->AI == 23) || (a->AI == 23 && b->AI == 19)) return TRUE;
  // the three giants of the added species: Obsidiana (30), Spinosaurus (31) and Iron Titan (32)
  return a->AI >= 30 && a->AI <= 32 && b->AI >= 30 && b->AI <= 32 && a->AI != b->AI;
}

// How attractive a target is for a predator: lower is better (roughly a distance)
static float PreyScore(TCharacter *hunter, TCharacter *prey, float d)
{
  TCombatInfo pci = GetCombatInfo(prey);
  float k = 0.5f + (pci.HP > 0 ? (float)prey->CombatHP / pci.HP : 1.f);  // weak prey first
  // Only the T-Rex (and the Yeti) is not bothered by horns, spikes and clubs
  if (pci.Role == ROLE_DEFENDER && !IS_TREX(hunter) && GetCombatInfo(hunter).HuntK <= 1.f) k *= 2.f;
  // Smaller prey than the hunter is easier
  float size = (CharacterRadius(prey) / CharacterRadius(hunter));
  if (size < 0.5f) size = 0.5f;
  if (size > 2.0f) size = 2.0f;
  k *= 0.5f + size * 0.5f;
  // Blood trail: wounded by the hunter
  if (prey->BloodTTime) k *= 0.5f;
  return d * k;
}


// Look for someone to fight with (or a carcass to eat), returns the index or -1
static int FindOpponent(int index, TCombatInfo &ci)
{
  TCharacter *cptr = &Characters[index];
  int best = -1;
  float bestd = 0.f;

  // Yeti and Indominus jump for flyers that pass low enough
  if (ci.Jumper)
    for (int c=0; c<ChCount; c++) {
      if (!IA_IsFlyer(&Characters[c])) continue;
      float d = CharacterDistance(cptr, &Characters[c]);
      if (d > 30.f * 256.f) continue;
      float gap = Characters[c].pos.y - GetLandH(cptr->pos.x, cptr->pos.z);
      if (gap > ci.JumpH + ModelHeight(cptr) * cptr->scale * 0.6f + 300.f) continue;
      if (best == -1 || d * 0.6f < bestd) { best = c; bestd = d * 0.6f; }
    }

  for (int c=0; c<ChCount; c++) {
    if (c == index || !CanFight(c)) continue;
    TCharacter *other = &Characters[c];
    TCombatInfo oci = GetCombatInfo(other);
    float d = CharacterDistance(cptr, other);
    float score;

    if (ci.Role == ROLE_PREDATOR) {
      if (oci.Role == ROLE_PREDATOR) {
        if (ci.Roar) {
          // the Indominus kills everything on land, except the raptors it commands
          if (IA_IsRaptor(other)) continue;
          score = d * 1.4f;
        } else {
          // other predators leave each other alone, except the Yeti and the T-Rex
          if (!IsRival(cptr, other) || d > RIVAL_RANGE) continue;
          score = d;
        }
      } else {
        if (d > (other->BloodTTime ? BLOOD_RANGE : HUNT_RANGE) * ci.HuntK) continue;
        score = PreyScore(cptr, other, d);
      }
    } else {
      if (oci.Role != ROLE_PREDATOR) continue;
      float range = (ci.Role == ROLE_DEFENDER) ? DEFEND_RANGE : FLEE_RANGE;
      // A stalking predator is noticed later, sharp eyes notice it sooner
      if (!IsRunning(other)) range *= STALK_SEEN * (0.5f + DinoInfo[cptr->CType].LookK);
      // Defenders also go for predators attacking anyone in their herd
      if (ci.Role == ROLE_DEFENDER && other->CombatTarget >= 0 && other->CombatTarget < ChCount &&
          Characters[other->CombatTarget].Health &&
          CharacterDistance(cptr, &Characters[other->CombatTarget]) < DEFEND_RANGE)
        range = HERD_RANGE + DEFEND_RANGE;
      if (d > range) continue;
      score = d;
    }

    if (IsOnWater(other)) continue;
    if (best == -1 || score < bestd) { best = c; bestd = score; }
  }

  // Nothing alive around: a hungry predator settles for a carcass
  if (best == -1 && ci.Role == ROLE_PREDATOR && ci.EatPhase != -1)
    for (int c=0; c<ChCount; c++) {
      if (!IsCarcass(c)) continue;
      float d = CharacterDistance(cptr, &Characters[c]);
      if (d > CARCASS_RANGE) continue;
      if (best == -1 || d < bestd) { best = c; bestd = d; }
    }

  return best;
}


// Herd mates of the same species close to `index` react to `predator` too
static void RaiseAlarm(int index, int predator)
{
  TCharacter *cptr = &Characters[index];
  for (int c=0; c<ChCount; c++) {
    if (c == index || !CanFight(c)) continue;
    TCharacter *mate = &Characters[c];
    if (mate->CType != cptr->CType || mate->CombatTarget != -1) continue;
    // defenders answer from anywhere on the map and gather to face the predator; the others, from a good way off
    float range = (GetCombatInfo(mate).Role == ROLE_DEFENDER) ? 1e9f : HERD_RANGE * 3.f;
    if (CharacterDistance(cptr, mate) > range) continue;
    Engage(c, predator);
    mate->HuntDelay = 1000;
    mate->ControlTime = 30 * 1000;      // called: it does not give up for being far from the predator
  }
}


// Pack mates of a hunting predator join the hunt
static void CallPack(int index, int target)
{
  TCharacter *cptr = &Characters[index];
  for (int c=0; c<ChCount; c++) {
    if (c == index || !CanFight(c)) continue;
    TCharacter *mate = &Characters[c];
    if (mate->CType != cptr->CType || mate->CombatTarget != -1 || mate->HuntDelay > 30*1000) continue;
    if (CharacterDistance(cptr, mate) > PACK_RANGE) continue;
    Engage(c, target);
    LogEvent(mate, "joins the pack hunting a", &Characters[target]);
  }
}


// The Yeti and the Indominus feed on what they kill: it gets back part of its life, and its fighting strength
static void IndoHeal(TCharacter *indo, float frac)
{
  if (indo->Health <= 0 || indo->MaxHealth <= 0) return;
  indo->Health = min(indo->MaxHealth, indo->Health + max(1, (int)(indo->MaxHealth * frac)));
  indo->CombatHP = min(GetCombatInfo(indo).HP, indo->CombatHP + max(1, (int)(GetCombatInfo(indo).HP * frac)));
}


static void KillCharacter(TCharacter *killer, TCharacter *victim)
{
  char t[128];
  victim->Health = 0;
  Characters_BloodOnDeath(victim);
  victim->CombatTarget = -1;
  victim->HeldBy = -1;
  if (GetCombatInfo(killer).Heals) IndoHeal(killer, 0.2f);
  AddElements(victim->pos.x, victim->pos.y + 120.f * victim->scale, victim->pos.z, 1, 40);

  wsprintf(t, "%s killed a %s", DinoInfo[killer->CType].Name, DinoInfo[victim->CType].Name);
  PrintLog("Combat: "); PrintLog(t); PrintLog("\n");
  if (VectorLength(SubVectors(PlayerPos, victim->pos)) < 60 * 256) AddMessage(t);

  // Keep the ambient population up, as when the player shoots one
  if (victim->AI < 10)
    Characters_AddSecondaryOne(victim->CType);
}


static void SetPhase(TCharacter *cptr, int phase, int prev_phase, int prev_ftime)
{
  if (cptr->Phase == phase) return;
  cptr->Phase = phase;
  cptr->FTime = 0;
  if (cptr->PPMorphTime > 128) {
    cptr->PrevPhase   = prev_phase;
    cptr->PrevPFTime  = prev_ftime;
    cptr->PPMorphTime = 0;
  }
}


// Turn towards (tx, tz) and move at `speed`, the same way the species AIs do
static void MoveTowards(TCharacter *cptr, TCombatInfo &ci, float tx, float tz, float speed)
{
  cptr->tgx = tx;
  cptr->tgz = tz;
  cptr->tgtime = 0;

  if (cptr->NoFindCnt) cptr->NoFindCnt--;
                  else cptr->tgalpha = FindVectorAlpha(tx - cptr->pos.x, tz - cptr->pos.z);

  BOOL avoid_water = (ci.Role != ROLE_PREDATOR);
  LookForAWay(cptr, avoid_water, TRUE);
  if (cptr->NoWayCnt>12) { cptr->NoWayCnt=0; cptr->NoFindCnt = 16 + rRand(20); }

  if (cptr->tgalpha < 0) cptr->tgalpha+=2*pi;
  if (cptr->tgalpha > 2*pi) cptr->tgalpha-=2*pi;

  //========== rotation to tgalpha ===================//
  float dalpha = (float)fabs(cptr->tgalpha - cptr->alpha);
  float drspd = dalpha; if (drspd>pi) drspd = 2*pi - drspd;

  float currspeed = 0;
  if (drspd > 0.02)
    if (cptr->tgalpha > cptr->alpha) currspeed = 0.6f + drspd*1.2f;
                                else currspeed =-0.6f - drspd*1.2f;
  if (dalpha > pi) currspeed*=-1;
  currspeed*=2.f;  // fighting, so turn faster than when roaming

  DeltaFunc(cptr->rspeed, currspeed, (float)TimeDt / 160.f);

  float tgbend = drspd/2;
  if (tgbend>pi/5) tgbend = pi/5;
  tgbend*= SGN(currspeed);
  DeltaFunc(cptr->bend, tgbend, (float)TimeDt / 800.f);

  float rspd = cptr->rspeed * TimeDt / 1024.f;
  if (drspd < fabs(rspd)) cptr->alpha = cptr->tgalpha;
                     else cptr->alpha+=rspd;

  if (cptr->alpha > pi * 2) cptr->alpha-= pi * 2;
  if (cptr->alpha < 0     ) cptr->alpha+= pi * 2;

  //========== movement ==============================//
  cptr->lookx = (float)cos(cptr->alpha);
  cptr->lookz = (float)sin(cptr->alpha);

  if (drspd > pi / 2.f) speed*=2.f - 2.f*drspd / pi;
  DeltaFunc(cptr->vspeed, speed, TimeDt / 500.f);

  // Every Carnivores 2 AI scales its movement by the model scale
  float k = cptr->vspeed * TimeDt * cptr->scale;
  MoveCharacter(cptr, cptr->lookx * k, cptr->lookz * k, avoid_water, TRUE);

  ThinkY_Beta_Gamma(cptr, ci.BLook, ci.GLook, ci.BLim, ci.GLim);
  cptr->tggamma+= cptr->rspeed / 8.0f;
  DeltaFunc(cptr->gamma, cptr->tggamma, TimeDt / 1624.f);
}


// Direction away from every predator around, the closest ones weighing more
static Vector3d FleeDirection(int index)
{
  TCharacter *cptr = &Characters[index];
  Vector3d away;
  away.x = away.y = away.z = 0.f;
  for (int c=0; c<ChCount; c++) {
    if (c == index || !CanFight(c)) continue;
    TCharacter *other = &Characters[c];
    if (GetCombatInfo(other).Role != ROLE_PREDATOR) continue;
    float d = CharacterDistance(cptr, other);
    if (d > FLEE_RANGE * 1.5f || d < 1.f) continue;
    away.x += (cptr->pos.x - other->pos.x) / (d * d);
    away.z += (cptr->pos.z - other->pos.z) / (d * d);
  }
  if (away.x == 0.f && away.z == 0.f) { away.x = cptr->lookx; away.z = cptr->lookz; }
  NormVector(away, 2048.f);
  return away;
}


/*
Drive the character at `index` if it is (or starts) fighting.
Returns FALSE when the species AI should animate it this frame instead.
*/
BOOL Combat_Animate(int index)
{
  TCharacter *cptr = &Characters[index];
  TCombatInfo ci = GetCombatInfo(cptr);
  if (ci.Role == ROLE_NONE) return FALSE;

  cptr->AttackDelay = max(0, cptr->AttackDelay - TimeDt);
  cptr->HuntDelay   = max(0, cptr->HuntDelay   - TimeDt);
  cptr->RoarCool    = max(0, cptr->RoarCool    - TimeDt);
  cptr->ControlTime = max(0, cptr->ControlTime - TimeDt);
  cptr->LeapCool    = max(0, cptr->LeapCool    - TimeDt);

  if (cptr->HeldBy >= 0 && HeldStep(cptr)) return TRUE;

  // Indominus: a started roar, leap or flight goes on whatever the hunter does
  if (cptr->RoarTime > 0 && IA_RoarStep(cptr)) return TRUE;
  if (cptr->LeapTime > 0) {
    if (IA_LeapStep(cptr)) return TRUE;
    cptr->AttackDelay = 0;                // it has landed: it bites at once
  }
  if (cptr->FleeTime > 0 && FleeStep(cptr, ci)) return TRUE;

  // The hunter always comes first
  if (cptr->State != 0) {
    if (cptr->CombatTarget != -1) EndCombat(cptr, FALSE);
    cptr->JumpTime = 0;
    return FALSE;
  }
  if (cptr->RoarTime > 0 && IA_RoarStep(cptr)) return TRUE;

  if (cptr->CombatTarget == -1) {
    if (cptr->CombatHP < ci.HP) {
      cptr->RegenTime-=TimeDt;
      if (cptr->RegenTime <= 0) { cptr->CombatHP++; cptr->RegenTime = REGEN_TIME; }
    }

    if (cptr->HuntDelay) return FALSE;
    cptr->HuntDelay = (ci.Role == ROLE_PREDATOR ? 3000 : 1000) + rRand(1000);

    // Wounded predators rest before hunting again
    if (ci.Role == ROLE_PREDATOR && !ci.Heals && cptr->CombatHP * 2 < ci.HP) return FALSE;
    if (IsOnWater(cptr)) return FALSE;

    int target = FindOpponent(index, ci);
    if (target == -1) return FALSE;

    Engage(index, target);
    TCharacter *tptr = &Characters[target];
    if (!tptr->Health) LogEvent(cptr, "goes to feed on a dead", tptr);
    else if (ci.Role == ROLE_PREDATOR) {
      LogEvent(cptr, "stalks a", tptr);
      if (ci.Pack) CallPack(index, target);
      if (ci.CallKin) Combat_CallKin(cptr, target);
    } else {
      LogEvent(cptr, ci.Role == ROLE_DEFENDER ? "charges a" : "flees from a", tptr);
      RaiseAlarm(index, target);
    }
  }

  //======== validate the fight =======================//
  int t = cptr->CombatTarget;
  if (t < 0 || t >= ChCount || Characters[t].StateF == 0xFF) {
    EndCombat(cptr, TRUE);
    return FALSE;
  }
  TCharacter *opp = &Characters[t];
  float dist = CharacterDistance(cptr, opp);
  float reach = (CharacterRadius(cptr) + CharacterRadius(opp)) * 0.8f + 150.f;

  cptr->CombatTime+=TimeDt;

  if (!opp->Health) {
    opp->HeldBy = -1;
    // Predators eat what they caught (or found), everyone else goes back to its business
    if (ci.Role != ROLE_PREDATOR || ci.EatPhase == -1 || !IsCarcass(t) ||
        dist > CARCASS_RANGE || cptr->CombatTime > MAX_CHASE_TIME) {
      EndCombat(cptr, TRUE);
      return FALSE;
    }
    if (!cptr->FeedTime && dist < reach * 1.5f) cptr->FeedTime = (15 + rRand(15)) * 1000;
  } else {
    BOOL flyer_opp = IA_IsFlyer(opp);
    BOOL called = cptr->ControlTime > 0;
    BOOL give_up = (!called && dist > ESCAPE_RANGE * (ci.Role == ROLE_PREDATOR ? ci.HuntK : 1.f)) || IsOnWater(cptr) ||
                   (!flyer_opp && IsOnWater(opp)) || (flyer_opp && cptr->CombatTime > 20000);
    if (ci.Role == ROLE_PREDATOR)
      give_up |= cptr->CombatTime > MAX_CHASE_TIME * (int)ci.HuntK || cptr->CombatHP * 4 < ci.HP;
    else
      give_up |= !called && opp->CombatTarget != index && dist > FLEE_RANGE * 1.5f &&
                 (ci.Role == ROLE_PREY || dist > DEFEND_RANGE * 2); // nobody is after us anymore

    if (give_up) {
      if (ci.Role == ROLE_PREDATOR) cptr->HuntDelay = 30 * 1000;
      EndCombat(cptr, TRUE);
      return FALSE;
    }
  }

  // The Indominus roars when it goes after something, and again now and then
  if (ci.Roar && !cptr->RoarCool && opp->Health && !cptr->JumpTime && dist < 70.f * 256.f) {
    LogEvent(cptr, "roars at a", opp);
    IA_StartRoar(cptr, t);
    return TRUE;
  }

  //======== animation =======================//
  int _Phase = cptr->Phase;
  int _FTime = cptr->FTime;
  BOOL NewPhase = FALSE;

  ProcessPrevPhase(cptr);
  cptr->FTime+=TimeDt;
  int anitime = cptr->pinfo->Animation[cptr->Phase].AniTime;
  if (anitime && cptr->FTime >= anitime) {
    cptr->FTime %= anitime;
    NewPhase = TRUE;
  }

  if (cptr->FeedTime) {
    cptr->FeedTime = max(1, cptr->FeedTime - TimeDt);
    SetPhase(cptr, ci.EatPhase, _Phase, _FTime);
    DeltaFunc(cptr->vspeed, 0, TimeDt / 400.f);
    // Standing still while eating, still settle on the terrain
    ThinkY_Beta_Gamma(cptr, ci.BLook, ci.GLook, ci.BLim, ci.GLim);
    if (cptr->FeedTime == 1) {
      if (ci.Heals) IndoHeal(cptr, 0.15f);
      cptr->HuntDelay = (60 + rRand(60)) * 1000 / (int)ci.HuntK;  // full: no hunting for a while (the Yeti is soon hungry again)
      EndCombat(cptr, TRUE);
    }
  } else if (!opp->Health) {
    // Walk up to the carcass
    SetPhase(cptr, ci.WalkPhase, _Phase, _FTime);
    MoveTowards(cptr, ci, opp->pos.x, opp->pos.z, dist < reach ? 0.f : ci.WalkSpeed);
  } else {
    BOOL attacking = (ci.AttackPhase != -1 && cptr->Phase == ci.AttackPhase && !NewPhase);

    BOOL flyer = IA_IsFlyer(opp);

    //======== attack =======================//
    if (ci.Role != ROLE_PREY && !flyer && cptr->AttackDelay == 0 && dist < reach &&
        AngleDifference(cptr->alpha, FindVectorAlpha(opp->pos.x - cptr->pos.x, opp->pos.z - cptr->pos.z)) < 0.8f) {
      cptr->AttackDelay = ci.AttackRate;
      opp->CombatHP-=ci.Damage;
      AddElements(opp->pos.x, opp->pos.y + 110.f * opp->scale, opp->pos.z, 1, 14 + ci.Damage * 4);   // blood
      opp->BloodTTime += 6000;
      if (ci.AttackPhase != -1) {
        SetPhase(cptr, ci.AttackPhase, _Phase, _FTime);
        attacking = TRUE;
      }

      if (opp->CombatHP <= 0) KillCharacter(cptr, opp);
      else if (ci.Grab && opp->HeldBy < 0 && opp->Health > 0) opp->HeldBy = index;   // it has it in its jaws
      else if (opp->CombatTarget != index && opp->State == 0) {
        // Hit: turn around to fight (defenders) or run (prey), and warn the herd
        Engage(t, index);
        RaiseAlarm(t, index);
      }
    }

    //======== movement =======================//
    if (flyer) {
      // Chase the flyer's shadow and jump when it is within reach
      float ground = GetLandH(cptr->pos.x, cptr->pos.z);
      float head = ModelHeight(cptr) * cptr->scale * 0.6f;
      if (!cptr->JumpTime && cptr->AttackDelay == 0 && dist < 1500.f * cptr->scale &&
          opp->pos.y - ground <= ci.JumpH + head)
        cptr->JumpTime = 1;
      SetPhase(cptr, ci.RunPhase, _Phase, _FTime);
      MoveTowards(cptr, ci, opp->pos.x, opp->pos.z, dist < 400.f ? ci.RunSpeed * 0.4f : ci.RunSpeed);
      if (cptr->JumpTime) {
        cptr->JumpTime += TimeDt;
        float k = (float)cptr->JumpTime / 1000.f;
        if (k >= 1.f) { cptr->JumpTime = 0; cptr->AttackDelay = 2500; }
        else {
          float off = ci.JumpH * 4.f * k * (1.f - k);
          cptr->pos.y = GetLandH(cptr->pos.x, cptr->pos.z) + off;
          if (k > 0.3f && k < 0.75f && dist < 1100.f * cptr->scale && opp->pos.y <= cptr->pos.y + head) {
            KillCharacter(cptr, opp);
            cptr->JumpTime = 0;
            cptr->AttackDelay = 2500;
          }
        }
      }
    } else if (ci.Role == ROLE_PREY) {
      if (!attacking) SetPhase(cptr, ci.RunPhase, _Phase, _FTime);
      Vector3d away = FleeDirection(index);
      // Prey tire out after a few seconds, so a long chase can end in a catch
      float stamina = 1.f - (float)max(0, cptr->CombatTime - PREY_STAMINA) / PREY_TIRED_TIME;
      if (stamina < 0.35f) stamina = 0.35f;
      MoveTowards(cptr, ci, cptr->pos.x + away.x, cptr->pos.z + away.z, ci.RunSpeed * stamina);
    } else {
      // Predators stalk at walking pace until close or seen, then charge
      BOOL stalking = ci.Role == ROLE_PREDATOR && dist > CHARGE_RANGE * cptr->scale &&
                      opp->CombatTarget != index;
      if (ci.LeapMax > 0.f && ci.Role == ROLE_PREDATOR && !cptr->LeapCool && !IsOnWater(cptr) &&
          dist > 700.f && dist < ci.LeapMax &&
          AngleDifference(cptr->alpha, FindVectorAlpha(opp->pos.x - cptr->pos.x, opp->pos.z - cptr->pos.z)) < 0.3f &&
          !TraceLook(cptr->pos.x, cptr->pos.y + 300.f * cptr->scale, cptr->pos.z, opp->pos.x, opp->pos.y + 200.f, opp->pos.z)) {
        // leaps at its prey, aiming where it is going to be
        if (IA_LeapStart(cptr, opp->pos.x + opp->lookx * opp->vspeed * opp->scale * 900.f,
                               opp->pos.z + opp->lookz * opp->vspeed * opp->scale * 900.f)) {
          LogEvent(cptr, "leaps at a", opp);
          return TRUE;
        }
      }
      if (ci.Ambush && stalking && opp->State == 0 && dist < 45.f * 256.f) {
        // Ambush: when the prey faces it and can see it, take cover or freeze; otherwise creep closer
        float dx = (cptr->pos.x - opp->pos.x) / max(dist, 1.f), dz = (cptr->pos.z - opp->pos.z) / max(dist, 1.f);
        BOOL faced = (dx * opp->lookx + dz * opp->lookz) > 0.3f;
        BOOL visible = !TraceLook(cptr->pos.x, cptr->pos.y + 300.f * cptr->scale, cptr->pos.z,
                                  opp->pos.x, opp->pos.y + 200.f, opp->pos.z);
        float cx, cz;
        if (faced && visible) {
          if (IA_FindCover(cptr, opp->pos.x, opp->pos.y + 200.f, opp->pos.z, &cx, &cz)) {
            SetPhase(cptr, ci.WalkPhase, _Phase, _FTime);
            MoveTowards(cptr, ci, cx, cz, ci.WalkSpeed * 1.4f);
          } else {
            SetPhase(cptr, ci.IdlePhase, _Phase, _FTime);
            MoveTowards(cptr, ci, opp->pos.x, opp->pos.z, 0.f);
          }
        } else {
          SetPhase(cptr, ci.WalkPhase, _Phase, _FTime);
          MoveTowards(cptr, ci, opp->pos.x, opp->pos.z, ci.WalkSpeed * 1.2f);
        }
      } else {
      if (!attacking) SetPhase(cptr, stalking ? ci.WalkPhase : ci.RunPhase, _Phase, _FTime);
      // Close enough: stop pushing into the opponent and keep facing it
      float speed = (dist < reach * 0.6f) ? 0.f : (stalking ? ci.WalkSpeed : ci.RunSpeed);
      MoveTowards(cptr, ci, opp->pos.x, opp->pos.z, speed);
      }
    }
  }

  if (_Phase != cptr->Phase || NewPhase)
    ActivateCharacterFx(cptr);

  anitime = cptr->pinfo->Animation[cptr->Phase].AniTime;
  if (anitime) cptr->FTime %= anitime;

  return TRUE;
}



//=================== life bars ========================//

// Fraction of its life a character has left: shots and fights both count
float Combat_LifeFraction(TCharacter *cptr)
{
  float f = 1.f;
  if (cptr->MaxHealth > 0) f = (float)cptr->Health / (float)cptr->MaxHealth;
  int hp = GetCombatInfo(cptr).HP;
  if (hp > 0) {
    float c = (float)cptr->CombatHP / (float)hp;
    if (c < f) f = c;
  }
  if (f < 0.f) f = 0.f;
  if (f > 1.f) f = 1.f;
  return f;
}


// Height of the model (first frame of its first animation, unscaled), cached per species
static float ModelHeight(TCharacter *cptr)
{
  static float cache[64];
  int t = cptr->CType;
  if (t < 0 || t >= 64) return 300.f;
  if (cache[t] == 0.f) {
    float h = 300.f;
    TCharacterInfo *ci = cptr->pinfo;
    if (ci && ci->mptr && ci->Animation[0].aniData && ci->Animation[0].FramesCount > 0) {
      short *d = ci->Animation[0].aniData;
      int vc = ci->mptr->VCount;
      float top = 0.f;
      for (int v=0; v<vc; v++) { float y = d[v*3+1] / 8.f; if (y > top) top = y; }
      if (top > 60.f) h = top;
    }
    cache[t] = h;
  }
  return cache[t];
}


#define LIFEBAR_RANGE (45.f * 256.f)
#define MAX_LIFEBARS  48

// Collects a bar above every living dinosaur the hunter can see and has the renderer draw them
void LifeBars_Render()
{
  if (TrophyMode || MyHealth <= 0 || DemoPoint.DemoTime) return;

  TLifeBar bars[MAX_LIFEBARS + 1];   // + the suit energy bar
  int n = 0;
  for (int c=0; c<ChCount && n<MAX_LIFEBARS; c++) {
    TCharacter *cptr = &Characters[c];
    if (!cptr->Health || cptr->StateF == 0xFF || !cptr->CType || !cptr->AI) continue;

    Vector3d d;
    d.x = cptr->pos.x - CameraX;
    d.y = cptr->pos.y - CameraY;
    d.z = cptr->pos.z - CameraZ;
    float dist = (float)sqrt(d.x*d.x + d.y*d.y + d.z*d.z);
    if (dist > LIFEBAR_RANGE || dist > ctViewR*256) continue;

    float height = ModelHeight(cptr) * cptr->scale;
    d.y += height + 90.f;
    Vector3d r = RotateVector(d);
    if (r.z > -256.f) continue;

    int sx = VideoCX - (int)(CameraW * r.x / r.z);
    int sy = VideoCY + (int)(CameraH * r.y / r.z);
    if (sx < 8 || sx > WinW - 8 || sy < 8 || sy > WinH - 8) continue;

    // not through hills and trees
    if (TraceLook(cptr->pos.x, cptr->pos.y + height * 0.6f, cptr->pos.z, CameraX, CameraY, CameraZ)) continue;

    int w = (int)(WinW * 0.085f * 2400.f / max(dist, 2400.f));
    if (w < 18) w = 18;
    bars[n].x = sx - w / 2;
    bars[n].y = sy;
    bars[n].w = w;
    bars[n].frac = Combat_LifeFraction(cptr);
    n++;
  }
  if (Suit_HudBar(&bars[n])) n++;
  if (n) Render_LifeBars(bars, n);
}



// The Indominus roar: every raptor on the map obeys. Each one goes after the dinosaurs near it if there are any,
// else after the roarer's target (a character), else after the hunter, and keeps at it for a while.
void Combat_CommandRaptors(TCharacter *indo, int target)
{
  for (int c=0; c<ChCount; c++) {
    TCharacter *r = &Characters[c];
    if (!IA_IsRaptor(r) || r == indo) continue;
    if (r->ControlTime > 0 && r->State != 0) continue;     // already sent
    r->ControlTime = 45 * 1000;

    int prey = -1;
    float bestd = 40.f * 256.f;
    for (int k=0; k<ChCount; k++) {
      TCharacter *o = &Characters[k];
      if (k == c || !o->Health || o->StateF == 0xFF || !o->CType || !o->AI || o == indo || IsOnWater(o)) continue;
      int role = GetCombatInfo(o).Role;
      if (role != ROLE_PREY && role != ROLE_DEFENDER) continue;
      float d = CharacterDistance(r, o);
      if (d < bestd) { bestd = d; prey = k; }
    }
    if (prey < 0 && target >= 0 && target < ChCount && target != c && Characters[target].Health && !IA_IsRaptor(&Characters[target]))
      prey = target;

    if (prey >= 0 && r->State == 0) {
      Engage(c, prey);
      r->HuntDelay = 0;
    } else if (prey < 0) {
      r->CombatTarget = -1;
      r->State = 2;
      r->AfraidTime = 45 * 1000;
      r->NoFindCnt = 0;
    }
    LogEvent(r, "obeys the roar of the", indo);
  }
}


// Every other one of the species of `cptr` answers its call. They go after `target` (a character) or the hunter (-1)
// and do not give up for a while.
void Combat_CallKin(TCharacter *cptr, int target)
{
  int index = (int)(cptr - Characters);
  for (int c=0; c<ChCount; c++) {
    TCharacter *k = &Characters[c];
    if (c == index || k->CType != cptr->CType || !k->Health || k->StateF == 0xFF || k->NetTime || k->Captured) continue;
    if (k->State != 0 && target >= 0) continue;
    k->ControlTime = 45 * 1000;
    if (target >= 0 && target < ChCount && Characters[target].Health) {
      if (k->CombatTarget == -1) { Engage(c, target); k->HuntDelay = 0; }
    } else if (k->State == 0) {
      k->CombatTarget = -1;
      k->State = 2;
      k->AfraidTime = 45 * 1000;
      k->NoFindCnt = 0;
    }
    LogEvent(k, "answers the call of its", cptr);
  }
}


//=================== Indominus: flight and raptor pack ========================//

BOOL PlaceCharacter(int ctype, BOOL near_player);   // Characters.cpp

#define FLEE_TIME (25 * 1000)

// Runs away from the hunter at full speed; TRUE while it does
static BOOL FleeStep(TCharacter *cptr, TCombatInfo &ci)
{
  cptr->FleeTime -= TimeDt;
  if (cptr->FleeTime <= 0 || !MyHealth) {
    // it gets away from the hunter and goes back to hunting, which is how it recovers
    cptr->FleeTime = 0;
    cptr->State = 0;
    cptr->AfraidTime = 0;
    cptr->HuntDelay = 0;
    cptr->CombatTarget = -1;
    SetNewTargetPlace(cptr, 8048.f);
    return FALSE;
  }
  cptr->State = 0;
  cptr->CombatTarget = -1;
  cptr->FeedTime = 0;

  float dx = cptr->pos.x - PlayerX, dz = cptr->pos.z - PlayerZ;
  float l = (float)sqrt(dx*dx + dz*dz);
  if (l < 1.f) { dx = cptr->lookx; dz = cptr->lookz; l = 1.f; }

  int _Phase = cptr->Phase, _FTime = cptr->FTime;
  ProcessPrevPhase(cptr);
  cptr->FTime += TimeDt;
  int at = cptr->pinfo->Animation[cptr->Phase].AniTime;
  BOOL newphase = FALSE;
  if (at && cptr->FTime >= at) { cptr->FTime %= at; newphase = TRUE; }
  SetPhase(cptr, ci.RunPhase, _Phase, _FTime);
  MoveTowards(cptr, ci, cptr->pos.x + dx / l * 2048.f, cptr->pos.z + dz / l * 2048.f, ci.RunSpeed * ci.FleeMul);
  if (_Phase != cptr->Phase || newphase) ActivateCharacterFx(cptr);
  at = cptr->pinfo->Animation[cptr->Phase].AniTime;
  if (at) cptr->FTime %= at;
  return TRUE;
}


// A pack of Velociraptors shows up around the hunter and goes for him
static void SummonRaptors(TCharacter *indo)
{
  int ctype = -1;
  for (int c=0; c<TotalC; c++)
    if (DinoInfo[c].AI == 22) { ctype = c; break; }      // Velociraptor
  if (ctype < 0) return;

  int n = 6 + rRand(4);
  for (int i=0; i<n; i++) {
    int idx = ChCount;
    if (!PlaceCharacter(ctype, TRUE)) break;
    TCharacter *r = &Characters[idx];
    r->alpha = FindVectorAlpha(PlayerX - r->pos.x, PlayerZ - r->pos.z);
    r->lookx = (float)cos(r->alpha);
    r->lookz = (float)sin(r->alpha);
    r->State = 2;
    r->AfraidTime = 60 * 1000;
    r->ControlTime = 60 * 1000;
    r->HuntDelay = 0;
    r->NoFindCnt = 0;
  }
  PrintLog("Combat: the Obsidiana calls a pack of Velociraptors\n");
}


// Called when a shot or blast would kill (or nearly kill) a character. The Yeti and the Indominus do not die the
// first time they are about to: they keep a sliver of life and flee from the hunter (the Yeti at top speed, calling
// the other Yetis; the Indominus roaring and calling a pack of raptors). Hit again while they flee and they die; if
// they come back wounded and are about to die without fleeing, they flee again. Meanwhile they hunt to recover.
BOOL Combat_NearDeath(int dino, float power, BOOL mort)
{
  if (dino < 0 || dino >= ChCount || !MyHealth) return FALSE;
  TCharacter *c = &Characters[dino];
  if (c->Health <= 0 || c->FleeTime > 0 || c->MaxHealth <= 0) return FALSE;
  TCombatInfo ci = GetCombatInfo(c);
  if (!ci.NearDeath) return FALSE;

  if (!mort && c->Health - power > c->MaxHealth * 0.15f) return FALSE;

  c->Health = max(1, min(c->Health, (int)(c->MaxHealth * 0.12f)));
  c->FleeTime = (ci.Roar ? FLEE_TIME : FLEE_TIME * 3 / 5) + rRand(8000);
  c->CombatTarget = -1;
  c->FeedTime = 0;
  c->LeapTime = 0;
  c->State = 0;
  AddElements(c->pos.x, c->pos.y + 150.f * c->scale, c->pos.z, 1, 50);

  if (ci.Roar) {
    SummonRaptors(c);
    IA_StartRoar(c, -1);          // the roar also sends every raptor on the map
  } else if (ci.CallKin) Combat_CallKin(c, -1);
  char t[96];
  wsprintf(t, "The %s flees!", DinoInfo[c->CType].Name);
  if (VectorLength(SubVectors(PlayerPos, c->pos)) < 120 * 256) AddMessage(t);
  PrintLog("Combat: "); PrintLog(t); PrintLog("\n");
  return TRUE;
}


//=================== held in the jaws ========================//

// A dinosaur held by a T-Rex is carried in its mouth, struggling, until it dies or the T-Rex lets go.
// TRUE while it is held (it does nothing else).
static BOOL HeldStep(TCharacter *cptr)
{
  int h = cptr->HeldBy;
  if (h < 0 || h >= ChCount) { cptr->HeldBy = -1; return FALSE; }
  TCharacter *holder = &Characters[h];
  if (!holder->Health || holder->StateF == 0xFF || holder->CombatTarget != (int)(cptr - Characters)) {
    cptr->HeldBy = -1;
    return FALSE;
  }
  float mouth = 0.55f * CharacterRadius(holder);
  cptr->pos.x = holder->pos.x + holder->lookx * mouth;
  cptr->pos.z = holder->pos.z + holder->lookz * mouth;
  cptr->pos.y = holder->pos.y + ModelHeight(holder) * holder->scale * 0.55f;
  cptr->alpha = holder->alpha + pi * 0.5f;
  if (cptr->alpha > pi * 2) cptr->alpha -= pi * 2;
  cptr->lookx = (float)cos(cptr->alpha);
  cptr->lookz = (float)sin(cptr->alpha);
  cptr->vspeed = 0.f;
  cptr->State = 0;

  TCombatInfo ci = GetCombatInfo(cptr);
  ProcessPrevPhase(cptr);
  cptr->FTime += TimeDt;
  int at = cptr->pinfo->Animation[cptr->Phase].AniTime;
  if (at && cptr->FTime >= at) cptr->FTime %= at;
  if (cptr->Phase != ci.RunPhase) { cptr->Phase = ci.RunPhase; cptr->FTime = 0; }   // it struggles
  cptr->beta = (float)sin(RealTime / 140.f) * 0.25f;
  return TRUE;
}
