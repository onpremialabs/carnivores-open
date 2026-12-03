#include "Hunt.h"
#include "stdio.h"

/*
AI for the Carnivores Ice Age animals, which run on this engine.

The Carnivores 2 species AIs pick animations by index (run = 0, walk = 1...), and
every Ice Age model orders its animations differently, so with those AIs the
animals slid around without moving their legs, the flyer walked on the ground,
the Yeti had no AI at all and nothing attacked the hunter.

Here one generic AI is driven by a profile per species (animation indices,
speeds, behaviour). It is only used when IceAgeMode is set (see ReadCharacters()).

  IA_FLEE   : runs away from the hunter.
  IA_DEFEND : the same, but once it has lost a third of its health it charges.
  IA_HUNT   : stalks and attacks the hunter. When it reaches him it plays its
              "hero" animation while the hunter plays the matching HUNTER1.CAR one.

The Yeti is bigger, faster and smart: it senses the hunter from far away, aims
where the hunter is going, does not lose track of him easily, and hunts
herbivores from much further than the others (see Combat.cpp).
*/

//=== implemented in Characters.cpp ===//
void ProcessPrevPhase(TCharacter *cptr);
void ActivateCharacterFx(TCharacter *cptr);
void ThinkY_Beta_Gamma(TCharacter *cptr, float blook, float glook, float blim, float glim);
void LookForAWay(TCharacter *cptr, BOOL wc, BOOL mc);
void MoveCharacter(TCharacter *cptr, float dx, float dz, BOOL wc, BOOL mc);
void SetNewTargetPlace(TCharacter *cptr, float R);
float CorrectedAlpha(float a, float b);
void AnimateDimor(TCharacter *cptr);
void AnimateDimorDead(TCharacter *cptr);

extern BOOL NewPhase;   // Characters.cpp
int CheckPlaceCollisionP(Vector3d &v);


static void SetProf(TIAProf &p, int ai, int mode,
                    int walk, int run, int i1, int i2, int i3, int die, int slp, int hero, int jump,
                    int hanim, float hfwd,
                    float wspd, float rspd, float turn, float smul,
                    float blook, float glook, float blim, float glim, BOOL smart,
                    int chp, int dmg, int rate, BOOL pack, float huntk, int wild)
{
  p.AI = ai; p.Mode = mode;
  p.Walk = walk; p.Run = run; p.Idle1 = i1; p.Idle2 = i2; p.Idle3 = i3;
  p.Die = die; p.Slp = slp; p.Hero = hero; p.Jump = jump;
  p.HunterAnim = hanim; p.HunterFwd = hfwd;
  p.WalkSpeed = wspd; p.RunSpeed = rspd; p.Turn = turn; p.ScaleMul = smul;
  p.BLook = blook; p.GLook = glook; p.BLim = blim; p.GLim = glim; p.Smart = smart;
  p.CombatHP = chp; p.Damage = dmg; p.AttackRate = rate; p.Pack = pack; p.HuntK = huntk; p.Wild = wild;
}

/*
Animation orders (from the .car files):
  pig       0 walk 1 run 2-4 idle 5 die 6 sleep
  bronto, hog, rhino   0 walk 1 run 2-4 idle 5 die 6 sleep 7 hero
  wolf      0 walk 1 run 2-4 idle 5 die 6 sleep 7 jump 8 hero
  diatryma  0 walk 1 run 2-3 idle 4 jump 5 slide 6 die 7 sleep 8 hero
  deer, mammoth   0 walk 1 run 2-3 idle 4 die 5 sleep 6 hero
  smilodon  0 walk 1 run 2-4 idle 5 die 6 sleep 7 jump 8 hero
  bear, yeti        0 walk 1 run 2-4 idle 5 die 6 sleep 7 hero
HUNTER1.CAR: 3 bronto 4 hog 5 wolf 6 rhino 7 diatryma 8 deer 9 smilodon 10 mammoth 11 bear 12 yeti
*/
const TIAProf* IA_GetProfile(int ai)
{
  static TIAProf prof[MAX_SPECIES];
  static BOOL ready = FALSE;
  if (!ready) {
    ready = TRUE;
    ZeroMemory(prof, sizeof(prof));
    for (int i=0; i<MAX_SPECIES; i++) prof[i].AI = -1;

    //                  AI Mode        Wlk Run I1 I2 I3 Die Slp Her Jmp  HAn HFwd   Walk  Run   Turn SMul  BLk  GLk  BLm   GLm  Smart  HP Dmg Rate  Pack HuntK Wild
    SetProf(prof[ 1],  1, IA_FLEE,      0, 1, 2, 3, 4,  5,  6, -1, -1,  -1,   0,  0.35f, 1.30f, 1.0f, 1.0f,  48,  24, 0.6f, 0.4f, FALSE,  3, 0,    0, FALSE, 1.0f, 0);
    SetProf(prof[10], 10, IA_DEFEND,    0, 1, 2, 3, 4,  5,  6,  7, -1,   3, 151,  0.30f, 1.10f, 0.9f, 1.0f, 128,  64, 0.6f, 0.4f, FALSE, 14, 2, 1800, FALSE, 1.0f, 0);
    SetProf(prof[11], 11, IA_DEFEND,    0, 1, 2, 3, 4,  5,  6,  7, -1,   4, 151,  0.40f, 1.50f, 1.2f, 1.0f,  64,  32, 0.6f, 0.4f, FALSE,  8, 1, 1000, FALSE, 1.0f, 0);
    SetProf(prof[12], 12, IA_HUNT,      0, 1, 2, 3, 4,  5,  6,  8,  7,   5, 201,  0.50f, 1.70f, 1.3f, 1.0f,  64,  32, 0.5f, 0.4f, FALSE,  7, 1,  800, TRUE,  1.0f, 3);
    SetProf(prof[13], 13, IA_DEFEND,    0, 1, 2, 3, 4,  5,  6,  7, -1,   6, 362,  0.30f, 1.40f, 1.0f, 1.0f, 128,  64, 0.6f, 0.4f, FALSE, 16, 3, 1500, FALSE, 1.0f, 0);
    SetProf(prof[14], 14, IA_DEFEND,    0, 1, 2, 3,-1,  6,  7,  8,  4,   7, 118,  0.45f, 1.70f, 1.3f, 1.0f,  48,  24, 0.6f, 0.4f, FALSE,  8, 1,  900, FALSE, 1.0f, 0);
    SetProf(prof[15], 15, IA_FLEE,      0, 1, 2, 3,-1,  4,  5,  6, -1,   8, 238,  0.40f, 1.90f, 1.3f, 1.0f,  64,  32, 0.7f, 0.4f, FALSE,  5, 0,    0, FALSE, 1.0f, 0);
    SetProf(prof[16], 16, IA_HUNT,      0, 1, 2, 3, 4,  5,  6,  8,  7,   9, 265,  0.45f, 1.90f, 1.3f, 1.0f,  64,  32, 0.5f, 0.4f, FALSE, 14, 3, 1100, FALSE, 1.0f, 2);
    SetProf(prof[17], 17, IA_DEFEND,    0, 1, 2, 3,-1,  4,  5,  6, -1,  10, 766,  0.30f, 1.00f, 0.8f, 1.0f, 192,  96, 0.5f, 0.3f, FALSE, 26, 4, 1800, FALSE, 1.0f, 0);
    SetProf(prof[18], 18, IA_HUNT,      0, 1, 2, 3, 4,  5,  6,  7, -1,  11, 286,  0.40f, 1.50f, 1.1f, 1.0f,  96,  48, 0.5f, 0.4f, FALSE, 20, 3, 1300, FALSE, 1.0f, 1);
    // The Yeti: bigger, faster, smarter, and it sees prey from twice as far
    //                  AI Mode        Wlk Run I1 I2 I3 Die Slp Her Jmp  HAn HFwd   Walk  Run   Turn SMul  BLk  GLk  BLm   GLm  Smart  HP Dmg Rate  Pack HuntK Wild
    // Carnivores 1 / 2 species added to the game. Their eat animation doubles as "hero" (the kill) and resting pose;
    // the kill uses the generic HUNTER1.CAR death (HAn 0) placed ahead of the animal (negative HFwd)
    SetProf(prof[20], 20, IA_HUNT,      1, 0, 6, 6,-1,  5,  7,  6,  4,   0,-170,  0.43f, 1.20f, 1.3f, 1.0f,  48,  24, 0.5f, 0.4f, FALSE, 12, 2,  900, TRUE,  1.0f, 2);
    SetProf(prof[21], 21, IA_HUNT,      1, 0, 6, 6,-1,  5,  7,  6,  4,   0,-170,  0.43f, 1.20f, 1.2f, 1.0f,  64,  32, 0.5f, 0.4f, FALSE, 10, 2, 1000, FALSE, 1.0f, 0);
    SetProf(prof[22], 22, IA_HUNT,      1, 0, 6, 6,-1,  5,  7,  6,  4,   0,-170,  0.43f, 1.20f, 1.4f, 1.0f,  48,  24, 0.5f, 0.4f, FALSE,  6, 1,  800, TRUE,  1.0f, 0);
    SetProf(prof[23], 23, IA_HUNT,      1, 0, 4, 6, 5,  8,  8,  9, -1,   0,-250,  0.76f, 2.49f, 0.9f, 1.0f, 348, 324, 0.5f, 0.4f, FALSE, 60, 4, 1400, FALSE, 1.0f, 0);
    SetProf(prof[31], 31, IA_HUNT,      1, 0, 4, 6, 5,  8,  8,  9, -1,   0,-250,  0.70f, 2.20f, 1.1f, 1.0f, 348, 324, 0.5f, 0.4f, FALSE, 50, 4, 1200, FALSE, 1.0f, 0);   // Spinosaurus
    SetProf(prof[32], 32, IA_HUNT,      1, 0, 4, 6, 5,  8,  8,  9, -1,   0,-320,  0.55f, 1.70f, 0.7f, 1.0f, 348, 324, 0.5f, 0.4f, FALSE, 100, 8, 1600, FALSE, 1.0f, 0);   // Iron Titan
    SetProf(prof[24], 24, IA_DEFEND,    1, 0, 3, 4,-1,  2,  5, -1, -1,  -1,   0,  0.36f, 0.96f, 0.8f, 1.0f, 128,  64, 0.6f, 0.4f, FALSE, 14, 2, 1800, FALSE, 1.0f, 0);
    SetProf(prof[25], 25, IA_DEFEND,    1, 0, 2, 3, 4,  5,  6, -1, -1,  -1,   0,  0.30f, 1.20f, 1.0f, 1.0f, 128,  64, 0.6f, 0.3f, FALSE, 16, 3, 1500, FALSE, 1.0f, 0);
    SetProf(prof[26], 26, IA_FLEE,      0, 1, 2, 3,-1,  4,  5, -1, -1,  -1,   0,  0.40f, 1.60f, 1.0f, 1.0f, 128,  64, 0.6f, 0.4f, FALSE,  6, 0,    0, FALSE, 1.0f, 0);
    SetProf(prof[27], 27, IA_DEFEND,    0, 1, 4, 5,-1,  3,  6, -1, -1,  -1,   0,  0.40f, 1.60f, 1.2f, 1.0f,  64,  32, 0.7f, 0.4f, FALSE,  8, 1, 1200, FALSE, 1.0f, 0);
    SetProf(prof[28], 28, IA_FLEE,      1, 0, 4, 5,-1,  3,  6, -1, -1,  -1,   0,  0.32f, 0.90f, 1.2f, 1.0f,  64,  32, 0.7f, 0.4f, FALSE,  3, 0,    0, FALSE, 1.0f, 0);
    SetProf(prof[29], 29, IA_FLEE,      1, 0, 3, 4,-1,  2,  5, -1, -1,  -1,   0,  0.30f, 0.60f, 1.0f, 1.0f,  64,  32, 0.7f, 0.4f, FALSE,  3, 0,    0, FALSE, 1.0f, 0);

    SetProf(prof[19], 19, IA_HUNT,      0, 1, 2, 3, 4,  5,  6,  7, -1,  12, 366,  0.60f, 2.50f, 1.5f, 1.5f, 128,  64, 0.5f, 0.4f, TRUE,  32, 4,  900, FALSE, 2.0f, 1);
    prof[19].JumpH = 1100.f;     // the Yeti jumps 17 m to catch flyers
    // it calls every other Yeti on the map when it hunts, and when it is about to die it bolts at top speed and
    // has to hunt other animals to get its health back
    prof[19].CallKin = TRUE; prof[19].NearDeath = TRUE; prof[19].Heals = TRUE; prof[19].FleeMul = 2.2f;

    // The Indominus Rex (T-Rex animations): bigger than a T-Rex, more agile (it turns twice as fast) and much smarter than
    // the Yeti. It ambushes (freezes or takes cover when it is being looked at), roars to send every raptor after its
    // target, hunts everything on land from the other end of the map and mauls the hunter (HUNTER1 "dead2"). It leaps
    // up to 30 m at its prey (flyers included) and, when it is about to die, flees and calls a pack of raptors
    // (Combat.cpp); it heals by eating dinosaurs.
    SetProf(prof[30], 30, IA_HUNT,      1, 0, 4, 6,-1,  8,  8,  9, -1,   1,-200,  0.80f, 2.70f, 1.8f, 1.0f, 348, 324, 0.5f, 0.4f, TRUE,  60, 6, 1000, FALSE, 6.0f, 0);
    prof[30].JumpH = 1920.f; prof[30].LeapMax = 1920.f;     // 30 m
    prof[30].NearDeath = TRUE; prof[30].Heals = TRUE; prof[30].FleeMul = 1.1f;
    prof[30].Ambush = TRUE; prof[30].Roar = TRUE; prof[30].RoarPhase = 2; prof[30].Sense = 60.f;
  }
  if (ai < 0 || ai >= MAX_SPECIES || prof[ai].AI == -1) return NULL;
  return &prof[ai];
}


//=== the hunter's motion, used to aim ahead of him ===//
static float PlayerVX = 0.f, PlayerVZ = 0.f;   // units per millisecond
static float LastPX = 0.f, LastPZ = 0.f;
static BOOL  HaveLastP = FALSE;

void IA_UpdatePlayerMotion()
{
  if (TimeDt > 0 && HaveLastP) {
    float vx = (PlayerX - LastPX) / (float)TimeDt;
    float vz = (PlayerZ - LastPZ) / (float)TimeDt;
    if (fabs(vx) > 4.f || fabs(vz) > 4.f) { vx = 0.f; vz = 0.f; }   // teleported
    PlayerVX += (vx - PlayerVX) * 0.2f;
    PlayerVZ += (vz - PlayerVZ) * 0.2f;
  }
  LastPX = PlayerX; LastPZ = PlayerZ;
  HaveLastP = TRUE;
}


static BOOL IsAttacker(TCharacter *cptr, const TIAProf *P)
{
  if (P->HunterAnim < 0 || P->Hero < 0) return FALSE;   // cannot hurt the hunter
  if (P->Mode == IA_HUNT) return TRUE;
  if (P->Mode == IA_DEFEND && cptr->MaxHealth > 0 && cptr->Health * 3 <= cptr->MaxHealth * 2) return TRUE;
  return FALSE;
}

static BOOL IsIdle(const TIAProf *P, int phase)
{
  return phase == P->Idle1 || phase == P->Idle2 || (P->Idle3 != -1 && phase == P->Idle3);
}

static int RandomIdle(const TIAProf *P)
{
  int n = (P->Idle3 != -1) ? 3 : 2;
  int r = rRand(n - 1);
  return (r == 0) ? P->Idle1 : (r == 1 ? P->Idle2 : P->Idle3);
}


// The hunter is dead: stand around (the killer finishes its attack first)
static void Stand(TCharacter *cptr, const TIAProf *P)
{
  int _Phase = cptr->Phase;
  int _FTime = cptr->FTime;

  ProcessPrevPhase(cptr);
  cptr->FTime += TimeDt;
  int at = cptr->pinfo->Animation[cptr->Phase].AniTime;
  if (at && cptr->FTime >= at) {
    cptr->FTime %= at;
    if (cptr->Phase == P->Hero || !IsIdle(P, cptr->Phase)) cptr->Phase = RandomIdle(P);
    else if (rRand(128) > 90) cptr->Phase = RandomIdle(P);
  }
  if (!IsIdle(P, cptr->Phase) && cptr->Phase != P->Hero) cptr->Phase = P->Idle1;

  if (_Phase != cptr->Phase) {
    cptr->FTime = 0;
    if (cptr->PPMorphTime > 128) {
      cptr->PrevPhase = _Phase;
      cptr->PrevPFTime = _FTime;
      cptr->PPMorphTime = 0;
    }
    ActivateCharacterFx(cptr);
  }
  at = cptr->pinfo->Animation[cptr->Phase].AniTime;
  if (at) cptr->FTime %= at;

  DeltaFunc(cptr->vspeed, 0, TimeDt / 300.f);
  DeltaFunc(cptr->rspeed, 0, TimeDt / 300.f);
  ThinkY_Beta_Gamma(cptr, P->BLook, P->GLook, P->BLim, P->GLim);
  DeltaFunc(cptr->gamma, cptr->tggamma, TimeDt / 1624.f);
  DeltaFunc(cptr->bend, 0, TimeDt / 800.f);
}


// The hunter's senses: a Yeti smells him from far away and keeps on his trail
static void SmartSenses(TCharacter *cptr)
{
  if (ObservMode) return;                     // an observer is not prey
  const TIAProf *P = IA_GetProfile(cptr->AI);
  float dx = PlayerX - cptr->pos.x;
  float dz = PlayerZ - cptr->pos.z;
  float d  = (float)sqrt(dx*dx + dz*dz);
  float sense = (CamoMode ? 0.6f : 1.f) * (P && P->Sense > 0.f ? P->Sense : 32.f) * 256.f;
  if (Suit_Cloaked()) {
    if (!P || !P->Roar) return;               // a cloaked hunter is not seen... except by the Indominus, from 1 km
    sense = 1000.f * 64.f;
  }
  // wounded and recovering, it does not go after the hunter unless he is right there
  if (P && P->Heals && cptr->Health * 2 < cptr->MaxHealth && !cptr->ControlTime) sense = min(sense, 10.f * 256.f);
  if (d < sense) {
    if (cptr->State == 0) {
      cptr->State = 2;
      if (P && P->CallKin) Combat_CallKin(cptr, -1);
    }
    cptr->AfraidTime = 30 * 1000;
  }
}


static void IA_Animate_Alive(TCharacter *cptr, const TIAProf *P)
{
   BOOL attacker = IsAttacker(cptr, P);
   NewPhase = FALSE;
   int _Phase = cptr->Phase;
   int _FTime = cptr->FTime;

   BOOL creep = FALSE, freeze = FALSE;      // ambush: approach quietly / stand still

   if (!MyHealth) { Stand(cptr, P); return; }
   if (P->Roar && IA_RoarStep(cptr)) return;

   if (cptr->State == 2) { if (cptr->Phase != P->Jump) NewPhase = TRUE; cptr->State = 1; }
   if (!attacker && cptr->AfraidTime) cptr->AfraidTime = max(0, cptr->AfraidTime - TimeDt);
   if (P->Smart) SmartSenses(cptr);
   if (cptr->State == 2) { NewPhase = TRUE; cptr->State = 1; }   // a smart one may have just noticed him

   int guard = 0;
TBEGIN:
   if (++guard > 8) cptr->tgtime = 0;

   float targetx = cptr->tgx;
   float targetz = cptr->tgz;
   float targetdx = targetx - cptr->pos.x;
   float targetdz = targetz - cptr->pos.z;
   float tdist = (float)sqrt( targetdx * targetdx + targetdz * targetdz );

   // distance to the hunter, measured from the mouth
   float playerdx = PlayerX - cptr->pos.x - cptr->lookx * 100 * cptr->scale;
   float playerdz = PlayerZ - cptr->pos.z - cptr->lookz * 100 * cptr->scale;
   float pdist = (float)sqrt( playerdx * playerdx + playerdz * playerdz );

   if (GetLandUpH(cptr->pos.x, cptr->pos.z) - GetLandH(cptr->pos.x, cptr->pos.z) > 180 * cptr->scale)
	   cptr->StateF |= csONWATER; else
	   cptr->StateF &= ~csONWATER;

//============================================//
   if (!attacker) {
     //=========== run away =================//
     if (cptr->State) {
	   if (!cptr->AfraidTime) {
		 cptr->State = 0;
		 SetNewTargetPlace(cptr, 8048.f);
		 if (guard < 8) goto TBEGIN;
	   }
	   nv.x = playerdx; nv.z = playerdz; nv.y = 0;
	   NormVector(nv, 2048.f);
       cptr->tgx = cptr->pos.x - nv.x;
       cptr->tgz = cptr->pos.z - nv.z;
	   cptr->tgtime = 0;
     }

     //======== exploring area ===============//
     if (!cptr->State) {
	   cptr->AfraidTime = 0;
	   if (pdist < 1024.f) {
		 cptr->State = 1;
		 cptr->AfraidTime = (6 + rRand(8)) * 1024;
		 cptr->Phase = P->Run;
		 if (guard < 8) goto TBEGIN;
	   }
	   if (tdist < 456) {
         SetNewTargetPlace(cptr, 8048.f);
	     if (guard < 8) goto TBEGIN;
       }
     }
   } else {
     //=========== go for the hunter =========//
     if (cptr->State) {
	   if (pdist > ctViewR*128 + OptAgres/4 && !P->Smart && !cptr->ControlTime) {
		 // lost him: wander off
	     nv.x = playerdx; nv.z = playerdz; nv.y = 0;
	     NormVector(nv, 2048.f);
         cptr->tgx = cptr->pos.x - nv.x;
         cptr->tgz = cptr->pos.z - nv.z;
		 cptr->tgtime = 0;
		 cptr->AfraidTime -= TimeDt;
		 if (cptr->AfraidTime <= 0) { cptr->AfraidTime = 0; cptr->State = 0; }
	   } else {
         cptr->tgx = PlayerX;
         cptr->tgz = PlayerZ;
         if (P->Smart) {
           // aim where the hunter is going to be
           float lead = pdist / (P->RunSpeed * cptr->scale);
           if (lead > 1500.f) lead = 1500.f;
           cptr->tgx += PlayerVX * lead;
           cptr->tgz += PlayerVZ * lead;
         }
		 cptr->tgtime = 0;
	   }

	   float reach = 200.f + 90.f * cptr->scale;
	   if (!(cptr->StateF & csONWATER) && cptr->Phase != P->Hero && P->Jump != -1)
	    if (pdist < 1324 * cptr->scale && pdist > 900 * cptr->scale)
	     if (AngleDifference(cptr->alpha, FindVectorAlpha(playerdx, playerdz)) < 0.2f)
	      if (cptr->Phase != P->Jump) { cptr->Phase = P->Jump; cptr->FTime = 0; NewPhase = FALSE; }

	   if (pdist < reach)
	    if (fabs(PlayerY - cptr->pos.y - 160 * cptr->scale) < 256 * cptr->scale) {
		  if (!(cptr->StateF & csONWATER)) {
		    // got him
		    cptr->vspeed /= 8.0f;
		    cptr->State = 1;
		    if (cptr->PPMorphTime > 128) {
		      cptr->PrevPhase = _Phase;
		      cptr->PrevPFTime = _FTime;
		      cptr->PPMorphTime = 0;
		    }
		    cptr->Phase = P->Hero;
		    cptr->FTime = 0;
		    ActivateCharacterFx(cptr);
		    AddDeadBody(cptr, P->HunterAnim);
		    return;
		  }
	    }
     }

     if (cptr->State && P->Roar && !cptr->RoarCool && pdist < P->Sense * 256.f) {
       IA_StartRoar(cptr, -1);
       return;
     }

     if (cptr->State && P->LeapMax > 0.f && !cptr->LeapCool && cptr->Phase != P->Hero && !(cptr->StateF & csONWATER) &&
         pdist > 700.f && pdist < P->LeapMax &&
         AngleDifference(cptr->alpha, FindVectorAlpha(playerdx, playerdz)) < 0.3f &&
         !TraceLook(cptr->pos.x, cptr->pos.y + 300.f * cptr->scale, cptr->pos.z, PlayerX, PlayerY + HeadY, PlayerZ)) {
       // leaps at the hunter, aiming where he is going to be
       if (IA_LeapStart(cptr, PlayerX + PlayerVX * 900.f, PlayerZ + PlayerVZ * 900.f)) return;
     }

     if (cptr->State && P->Ambush && pdist > 16.f * 256.f && pdist < 55.f * 256.f) {
       // hunter looking this way and able to see it: take cover, or freeze if there is none; else creep closer
       float dx = (cptr->pos.x - PlayerX) / max(pdist, 1.f), dz = (cptr->pos.z - PlayerZ) / max(pdist, 1.f);
       BOOL faced = (dx * (float)sin(CameraAlpha) - dz * (float)cos(CameraAlpha)) > 0.3f;
       BOOL visible = !TraceLook(cptr->pos.x, cptr->pos.y + 300.f * cptr->scale, cptr->pos.z,
                                 PlayerX, PlayerY + HeadY, PlayerZ);
       if (faced && visible) {
         float cx, cz;
         if (IA_FindCover(cptr, PlayerX, PlayerY + HeadY, PlayerZ, &cx, &cz)) { cptr->tgx = cx; cptr->tgz = cz; creep = TRUE; }
         else freeze = TRUE;
       } else creep = TRUE;
     }

     if (!cptr->State) {
	   if (tdist < 456) {
         SetNewTargetPlace(cptr, 8048.f);
	     if (guard < 8) goto TBEGIN;
       }
     }
   }

   if (pdist < 2048) cptr->NoFindCnt = 0;
   if (cptr->NoFindCnt) cptr->NoFindCnt--; else
   {
    cptr->tgalpha = CorrectedAlpha(FindVectorAlpha(cptr->tgx - cptr->pos.x, cptr->tgz - cptr->pos.z), cptr->alpha);
    if (cptr->State) {
      if (attacker && !P->Smart && pdist > 1648) cptr->tgalpha += (float)sin(RealTime/824.f) / 2.f;     // zig-zag
      if (!attacker) cptr->tgalpha += (float)sin(RealTime/1024.f) / 3.f;
    }
   }

   LookForAWay(cptr, !attacker, TRUE);
   if (cptr->NoWayCnt > 12) { cptr->NoWayCnt = 0; cptr->NoFindCnt = 16 + rRand(20); }

   if (cptr->tgalpha < 0) cptr->tgalpha += 2*pi;
   if (cptr->tgalpha > 2*pi) cptr->tgalpha -= 2*pi;

//===============================================//

   ProcessPrevPhase(cptr);

//======== select new phase =======================//
   cptr->FTime += TimeDt;
   if (cptr->FTime >= cptr->pinfo->Animation[cptr->Phase].AniTime) {
       cptr->FTime %= cptr->pinfo->Animation[cptr->Phase].AniTime;
       NewPhase = TRUE; }

   if (cptr->Phase == P->Hero) cptr->Phase = P->Run;     // (only when it did not get him)

   if (P->Jump != -1 && cptr->Phase == P->Jump) {
     if (NewPhase) cptr->Phase = P->Run;
   } else
   if (!cptr->State) {
     // roaming: walk, with a rest from time to time
     if (NewPhase || !(cptr->Phase == P->Walk || IsIdle(P, cptr->Phase))) {
       if (IsIdle(P, cptr->Phase)) {
         if (rRand(128) > 64) cptr->Phase = P->Walk; else cptr->Phase = RandomIdle(P);
       } else {
         if (rRand(128) > 118) cptr->Phase = RandomIdle(P); else cptr->Phase = P->Walk;
       }
     }
   } else {
     if (fabs(cptr->tgalpha - cptr->alpha) < 1.0 ||
         fabs(cptr->tgalpha - cptr->alpha) > 2*pi - 1.0)
             cptr->Phase = P->Run; else cptr->Phase = P->Walk;
   }
   if ((cptr->StateF & csONWATER) && cptr->Phase == P->Run) cptr->Phase = P->Walk;
   if (freeze) cptr->Phase = P->Idle1; else if (creep) cptr->Phase = P->Walk;

//====== process phase changing ===========//
   if ( (_Phase != cptr->Phase) || NewPhase)
	 ActivateCharacterFx(cptr);

   if (_Phase != cptr->Phase) {
    //==== set proportional FTime for better morphing =//
    if (MORPHP && (_Phase == P->Walk || _Phase == P->Run) && (cptr->Phase == P->Walk || cptr->Phase == P->Run))
        cptr->FTime = _FTime * cptr->pinfo->Animation[cptr->Phase].AniTime / cptr->pinfo->Animation[_Phase].AniTime + 64;
    else if (!NewPhase) cptr->FTime = 0;

    if (cptr->PPMorphTime > 128) {
     cptr->PrevPhase = _Phase;
     cptr->PrevPFTime  = _FTime;
     cptr->PPMorphTime = 0; }
   }

   cptr->FTime %= cptr->pinfo->Animation[cptr->Phase].AniTime;

   //========== rotation to tgalpha ===================//
   float rspd, currspeed = 0, tgbend;
   float dalpha = (float)fabs(cptr->tgalpha - cptr->alpha);
   float drspd = dalpha; if (drspd>pi) drspd = 2*pi - drspd;

   if (IsIdle(P, cptr->Phase)) goto SKIPROT;

   if (drspd > 0.02)
    if (cptr->tgalpha > cptr->alpha) currspeed = 0.6f + drspd*1.2f;
                                else currspeed =-0.6f - drspd*1.2f;
   currspeed *= P->Turn;
   if (cptr->State && cptr->AfraidTime) currspeed *= 1.8f;
   if (dalpha > pi) currspeed *= -1;
   if ((cptr->StateF & csONWATER) || cptr->Phase == P->Walk) currspeed /= 1.4f;

   DeltaFunc(cptr->rspeed, currspeed, (float)TimeDt / 180.f);

   tgbend = drspd/2;
   if (tgbend > pi/5) tgbend = pi/5;
   tgbend *= SGN(currspeed);
   if (fabs(tgbend) > fabs(cptr->bend)) DeltaFunc(cptr->bend, tgbend, (float)TimeDt / 800.f);
                                   else DeltaFunc(cptr->bend, tgbend, (float)TimeDt / 600.f);

   rspd = cptr->rspeed * TimeDt / 1024.f;
   if (drspd < fabs(rspd)) cptr->alpha = cptr->tgalpha;
                      else cptr->alpha += rspd;

   if (cptr->alpha > pi * 2) cptr->alpha -= pi * 2;
   if (cptr->alpha < 0     ) cptr->alpha += pi * 2;

SKIPROT:

//========== movement ==============================//
   cptr->lookx = (float)cos(cptr->alpha);
   cptr->lookz = (float)sin(cptr->alpha);

   float curspeed = 0;
   if (cptr->Phase == P->Run ) curspeed = P->RunSpeed;
   if (cptr->Phase == P->Walk) curspeed = P->WalkSpeed;
   if (P->Jump != -1 && cptr->Phase == P->Jump) curspeed = P->RunSpeed * 0.95f;
   if (creep) curspeed = P->WalkSpeed * 1.5f;
   if (freeze) curspeed = 0.f;
   if (cptr->StateF & csONWATER) curspeed *= 0.7f;

   if (drspd > pi / 2.f) curspeed *= 2.f - 2.f*drspd / pi;

   DeltaFunc(cptr->vspeed, curspeed, TimeDt / 500.f);
   if (P->Jump != -1 && cptr->Phase == P->Jump) cptr->vspeed = curspeed;

   MoveCharacter(cptr, cptr->lookx * cptr->vspeed * TimeDt * cptr->scale,
	                   cptr->lookz * cptr->vspeed * TimeDt * cptr->scale, !attacker, TRUE);

//============ Y movement =================//
   if (cptr->StateF & csONWATER) {
    cptr->pos.y = GetLandUpH(cptr->pos.x, cptr->pos.z) - 200 * cptr->scale;
    cptr->beta /= 2;
    cptr->tggamma = 0;
   } else {
	ThinkY_Beta_Gamma(cptr, P->BLook, P->GLook, P->BLim, P->GLim);
   }

   if (cptr->Phase == P->Walk) cptr->tggamma += cptr->rspeed / 10.0f;
                          else cptr->tggamma += cptr->rspeed / 8.0f;
   if (P->Jump != -1 && cptr->Phase == P->Jump) cptr->tggamma = 0;
   DeltaFunc(cptr->gamma, cptr->tggamma, TimeDt / 1624.f);
}


static void IA_Animate_Dead(TCharacter *cptr, const TIAProf *P)
{
  if (cptr->Phase != P->Die && cptr->Phase != P->Slp) {
    if (cptr->PPMorphTime > 128) {
     cptr->PrevPhase = cptr->Phase;
     cptr->PrevPFTime  = cptr->FTime;
     cptr->PPMorphTime = 0; }

    cptr->FTime = 0;
    cptr->Phase = P->Die;
	ActivateCharacterFx(cptr);
  } else {
    ProcessPrevPhase(cptr);

    cptr->FTime += TimeDt;
    if (cptr->FTime >= cptr->pinfo->Animation[cptr->Phase].AniTime)
		if (Tranq && P->Slp != P->Die) {     // (when it sleeps with its death animation, that one plays only once)
			cptr->FTime = 0;
			cptr->Phase = P->Slp;
			ActivateCharacterFx(cptr);
		} else
        cptr->FTime = cptr->pinfo->Animation[cptr->Phase].AniTime - 1;
  }

//======= movement ===========//
   DeltaFunc(cptr->vspeed, 0, TimeDt / 800.f);
   cptr->pos.x += cptr->lookx * cptr->vspeed * TimeDt;
   cptr->pos.z += cptr->lookz * cptr->vspeed * TimeDt;

   ThinkY_Beta_Gamma(cptr, 100, 96, 0.6f, 0.5f);
   DeltaFunc(cptr->gamma, cptr->tggamma, TimeDt / 1600.f);
}


BOOL IA_Animate(TCharacter *cptr)
{
  if (cptr->AI == 0) return FALSE;                 // the hunter's body

  if (cptr->AI == 2 || cptr->AI == 3) {            // Archaeopteryx and Dimorphodon: they fly
    if (cptr->Health) AnimateDimor(cptr); else AnimateDimorDead(cptr);
    return TRUE;
  }

  const TIAProf *P = IA_GetProfile(cptr->AI);
  if (!P) return TRUE;                             // unknown species: leave it alone

  if (cptr->Health) IA_Animate_Alive(cptr, P);
  else              IA_Animate_Dead(cptr, P);
  return TRUE;
}


//=================== Yeti / Indominus abilities ========================//

BOOL IA_IsRaptor(TCharacter *c)
{
  return IceAgeMode && c->Health && c->StateF != 0xFF && (c->AI == 20 || c->AI == 22);
}

BOOL IA_IsFlyer(TCharacter *c)
{
  return IceAgeMode && c->Health && c->StateF != 0xFF && (c->AI == 2 || c->AI == 3);
}


// A spot close to `cptr` that the point (tx, ty, tz) cannot see, no farther from it than `cptr` is now.
// The answer is kept for a moment so the animal does not change its mind every frame.
BOOL IA_FindCover(TCharacter *cptr, float tx, float ty, float tz, float *cx, float *cz)
{
  if (cptr->HideTime > 0) cptr->HideTime = max(0, cptr->HideTime - TimeDt);
  else if (cptr->HideTime < 0) cptr->HideTime = min(0, cptr->HideTime + TimeDt);
  if (cptr->HideTime > 0) { *cx = cptr->HideX; *cz = cptr->HideZ; return TRUE; }
  if (cptr->HideTime < 0) return FALSE;

  float here = (float)sqrt((cptr->pos.x - tx)*(cptr->pos.x - tx) + (cptr->pos.z - tz)*(cptr->pos.z - tz));
  float best = 1e9f;
  BOOL found = FALSE;
  for (int k=0; k<16; k++) {
    float a = k * pi / 8.f;
    float r = (4.f + (k & 3) * 2.f) * 256.f;
    Vector3d p;
    p.x = cptr->pos.x + (float)cos(a) * r;
    p.z = cptr->pos.z + (float)sin(a) * r;
    p.y = GetLandH(p.x, p.z);
    if (CheckPlaceCollisionP(p)) continue;
    float d = (float)sqrt((p.x - tx)*(p.x - tx) + (p.z - tz)*(p.z - tz));
    if (d > here + 3.f * 256.f) continue;
    if (!TraceLook(p.x, p.y + 300.f * cptr->scale, p.z, tx, ty, tz)) continue;     // still in sight
    if (d < best) { best = d; *cx = p.x; *cz = p.z; found = TRUE; }
  }
  if (found) { cptr->HideX = *cx; cptr->HideZ = *cz; cptr->HideTime = 1500; }
  else cptr->HideTime = -1200;
  return found;
}


// Plays the roar animation; TRUE while the character is roaring (the caller does nothing else that frame)
BOOL IA_RoarStep(TCharacter *cptr)
{
  if (cptr->RoarTime <= 0) return FALSE;
  const TIAProf *P = IA_GetProfile(cptr->AI);
  if (!P || P->RoarPhase < 0) { cptr->RoarTime = 0; return FALSE; }
  cptr->RoarTime -= TimeDt;
  if (cptr->RoarTime <= 0) { cptr->RoarTime = 0; return FALSE; }

  ProcessPrevPhase(cptr);
  cptr->FTime += TimeDt;
  int at = cptr->pinfo->Animation[cptr->Phase].AniTime;
  if (at) cptr->FTime %= at;
  DeltaFunc(cptr->vspeed, 0, TimeDt / 250.f);
  DeltaFunc(cptr->rspeed, 0, TimeDt / 250.f);
  ThinkY_Beta_Gamma(cptr, P->BLook, P->GLook, P->BLim, P->GLim);
  DeltaFunc(cptr->gamma, cptr->tggamma, TimeDt / 1624.f);
  DeltaFunc(cptr->bend, 0, TimeDt / 800.f);
  return TRUE;
}


// A leap: in a parabola, at the speed it would run at, ending with its jaws on (tx, tz). The cooldown keeps it from
// leaping again at once.
BOOL IA_LeapStart(TCharacter *cptr, float tx, float tz)
{
  const TIAProf *P = IA_GetProfile(cptr->AI);
  if (!P || P->LeapMax <= 0.f || cptr->LeapTime > 0 || cptr->LeapCool > 0 || (cptr->StateF & csONWATER)) return FALSE;
  float dx = tx - cptr->pos.x, dz = tz - cptr->pos.z;
  float d = (float)sqrt(dx*dx + dz*dz);
  if (d < 700.f || d > P->LeapMax + 300.f) return FALSE;

  float land = d - 120.f * cptr->scale;
  float dur = max(700.f, land / (P->RunSpeed * cptr->scale * 1.6f));
  cptr->LeapDur  = (int)dur;
  cptr->LeapVX   = dx / d * land / dur;
  cptr->LeapVZ   = dz / d * land / dur;
  cptr->LeapPeak = min(P->JumpH, 250.f + d * 0.3f);
  cptr->LeapTime = 1;
  cptr->LeapCool = 5000 + rRand(3000);

  cptr->alpha = cptr->tgalpha = FindVectorAlpha(dx, dz);
  cptr->lookx = (float)cos(cptr->alpha);
  cptr->lookz = (float)sin(cptr->alpha);
  if (cptr->Phase != P->Run) {
    if (cptr->PPMorphTime > 128) {
      cptr->PrevPhase = cptr->Phase;
      cptr->PrevPFTime = cptr->FTime;
      cptr->PPMorphTime = 0;
    }
    cptr->Phase = P->Run;
    cptr->FTime = 0;
  }
  ActivateCharacterFx(cptr);
  return TRUE;
}


// TRUE while the character is in the air (the caller does nothing else that frame)
BOOL IA_LeapStep(TCharacter *cptr)
{
  if (cptr->LeapTime <= 0) return FALSE;
  cptr->LeapTime += TimeDt;
  if (cptr->LeapTime >= cptr->LeapDur) {
    cptr->LeapTime = 0;
    cptr->vspeed = 0.f;
    cptr->pos.y = GetLandH(cptr->pos.x, cptr->pos.z);
    return FALSE;
  }

  ProcessPrevPhase(cptr);
  cptr->FTime += TimeDt;
  int at = cptr->pinfo->Animation[cptr->Phase].AniTime;
  if (at) cptr->FTime %= at;

  MoveCharacter(cptr, cptr->LeapVX * TimeDt, cptr->LeapVZ * TimeDt, FALSE, TRUE);
  float k = (float)cptr->LeapTime / (float)cptr->LeapDur;
  cptr->pos.y = GetLandH(cptr->pos.x, cptr->pos.z) + cptr->LeapPeak * 4.f * k * (1.f - k);
  return TRUE;
}


void Combat_CommandRaptors(TCharacter *indo, int target);   // Combat.cpp

// The roar: heard from far away, it sends every raptor in the area after `target` (a character) or the hunter
void IA_StartRoar(TCharacter *cptr, int target)
{
  const TIAProf *P = IA_GetProfile(cptr->AI);
  if (!P || P->RoarPhase < 0) return;
  if (cptr->PPMorphTime > 128) {
    cptr->PrevPhase = cptr->Phase;
    cptr->PrevPFTime = cptr->FTime;
    cptr->PPMorphTime = 0;
  }
  cptr->Phase = P->RoarPhase;
  cptr->FTime = 0;
  cptr->RoarTime = cptr->pinfo->Animation[cptr->Phase].AniTime;
  cptr->RoarCool = 26000 + rRand(8000);

  int fx = cptr->pinfo->Anifx[cptr->Phase];
  if (fx != -1 && !UNDERWATER &&
      VectorLength(SubVectors(PlayerPos, cptr->pos)) < 120 * 256)     // the roar carries much farther than a normal sound
    AddVoice3d(cptr->pinfo->SoundFX[fx].length, cptr->pinfo->SoundFX[fx].lpData, cptr->pos.x, cptr->pos.y, cptr->pos.z);
  if (VectorLength(SubVectors(PlayerPos, cptr->pos)) < 90 * 256) AddMessage("The Obsidiana roars!");
  PrintLog("Combat: the Obsidiana roars\n");
  Combat_CommandRaptors(cptr, target);
}
