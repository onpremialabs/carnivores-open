/*
Nanosuit-style hunter abilities (Suit.cpp)

One mode at a time, switched with F1..F4 (press again to turn it off):
  F1  Armor     a dinosaur's killing bite is absorbed, at an energy cost per hit
  F2  Speed     walk and run faster
  F3  Strength  higher jumps and more damage per shot
  F4  Cloak     the dinosaurs do not notice the hunter; shooting breaks it

Every mode drains energy while it is on. With no mode the energy recharges after a short delay.
If it runs dry the suit shuts down and stays locked until it recovers a little.
*/

#include "Hunt.h"

#define SUIT_MAX        100.f
#define SUIT_REGEN      14.f      // per second, no mode active
#define SUIT_REGEN_WAIT 1200      // ms after a mode is switched off
#define SUIT_RELOCK     25.f      // energy needed to use the suit again after it ran dry

#define ARMOR_HIT_COST  30.f      // energy per absorbed bite
#define ARMOR_GRACE     2200      // ms without being hurt after an absorbed bite
#define SPEED_MUL       1.8f
#define JUMP_MUL        1.9f
#define DAMAGE_MUL      1.6f
#define CLOAK_LOSE_DIST (22.f * 256.f)  // dinosaurs farther than this lose the trail when the cloak goes on

static const char *ModeName[] = { "", "ARMOR", "SPEED", "STRENGTH", "CLOAK" };
static const float ModeDrain[] = { 0.f, 3.f, 14.f, 7.f, 11.f };    // energy per second

static int  RegenWait = 0;
static int  ArmorGrace = 0;
static BOOL Exhausted = FALSE;

// Hunter health: a bite hurts instead of killing, and the wound heals slowly
#define BITE_GRACE   2000    // ms without being bitten again
#define REGEN_WAIT   4000    // ms before the wound starts to heal
#define REGEN_NORMAL 4.f     // health/ms (what the game always had: breath after diving)
#define REGEN_WOUND  1.2f    // health/ms while recovering from bites
static int  BiteGrace = 0, RegenDelay = 0;
static BOOL Wounded = FALSE;


static void SetMode(int mode)
{
  if (SuitMode == mode) return;
  SuitMode = mode;
  RegenWait = SUIT_REGEN_WAIT;

  char t[64];
  if (mode) wsprintf(t, "Suit: %s on", ModeName[mode]);
       else lstrcpy(t, "Suit off");
  AddMessage(t);

  if (mode == SUIT_CLOAK)
    for (int c=0; c<ChCount; c++) {
      TCharacter *cptr = &Characters[c];
      if (!cptr->Health || cptr->AI < 10) continue;
      float dx = cptr->pos.x - PlayerX, dz = cptr->pos.z - PlayerZ;
      if (dx*dx + dz*dz > CLOAK_LOSE_DIST * CLOAK_LOSE_DIST) { cptr->State = 0; cptr->AfraidTime = 0; }
    }
}


void Suit_Reset()
{
  SuitMode = SUIT_NONE;
  SuitEnergy = SUIT_MAX;
  RegenWait = 0;
  ArmorGrace = 0;
  Exhausted = FALSE;
  BiteGrace = RegenDelay = 0;
  Wounded = FALSE;
}


void Suit_Toggle(int mode)
{
  if (!MyHealth || TrophyMode || ObservMode) return;
  if (SuitMode == mode) { SetMode(SUIT_NONE); return; }
  if (Exhausted) { AddMessage("Suit recharging"); return; }
  SetMode(mode);
}


void Suit_Update()
{
  if (BiteGrace  > 0) BiteGrace  -= TimeDt;
  if (RegenDelay > 0) RegenDelay -= TimeDt;
  if (!MyHealth || TrophyMode) { SuitMode = SUIT_NONE; return; }

  if (ArmorGrace > 0) ArmorGrace -= TimeDt;
  float dt = TimeDt / 1000.f;

  if (SuitMode) {
    SuitEnergy -= ModeDrain[SuitMode] * dt;
    RegenWait = SUIT_REGEN_WAIT;
    if (SuitEnergy <= 0.f) {
      SuitEnergy = 0.f;
      Exhausted = TRUE;
      SetMode(SUIT_NONE);
      AddMessage("Suit energy depleted");
    }
  } else {
    if (RegenWait > 0) RegenWait -= TimeDt;
    else SuitEnergy = min(SUIT_MAX, SuitEnergy + SUIT_REGEN * dt);
    if (Exhausted && SuitEnergy >= SUIT_RELOCK) Exhausted = FALSE;
  }
}


// A dinosaur's bite is about to kill the hunter. TRUE = the armor took it.
BOOL Suit_AbsorbHit()
{
  if (SuitMode != SUIT_ARMOR) return FALSE;
  if (ArmorGrace > 0) return TRUE;
  if (SuitEnergy < ARMOR_HIT_COST) return FALSE;
  SuitEnergy -= ARMOR_HIT_COST;
  ArmorGrace = ARMOR_GRACE;
  AddMessage("Armor absorbed a bite");
  return TRUE;
}


void Suit_OnShoot()
{
  if (SuitMode == SUIT_CLOAK) SetMode(SUIT_NONE);
}


BOOL  Suit_Cloaked()    { return SuitMode == SUIT_CLOAK; }
float Suit_SpeedMul()   { return SuitMode == SUIT_SPEED    ? SPEED_MUL  : 1.f; }
float Suit_JumpMul()    { return SuitMode == SUIT_STRENGTH ? JUMP_MUL   : 1.f; }
float Suit_DamageMul()  { return SuitMode == SUIT_STRENGTH ? DAMAGE_MUL : 1.f; }


// Energy bar for the HUD, only while the suit is in use or recharging
BOOL Suit_HudBar(TLifeBar *bar)
{
  if (!MyHealth || TrophyMode) return FALSE;
  if (!SuitMode && SuitEnergy >= SUIT_MAX) return FALSE;
  bar->w = WinW / 6;
  bar->x = 10;
  bar->y = 36;
  bar->frac = SuitEnergy / SUIT_MAX;
  return TRUE;
}


// A dinosaur has the hunter in its jaws. TRUE = the hunter lives: the armor took it, the bite only hurt
// (blood, knock back, a wound that heals slowly) or it was still too soon after the last one.
BOOL Hunter_TakeBite(TCharacter *cptr)
{
  if (Suit_AbsorbHit()) return TRUE;
  if (BiteGrace > 0) return TRUE;

  float frac = 0.25f + 0.1f * DinoInfo[cptr->CType].Mass;     // the bigger the animal, the worse the bite
  if (frac > 0.65f) frac = 0.65f;
  int dmg = (int)(MAX_HEALTH * frac);
  if (MyHealth <= dmg) return FALSE;                          // this one kills

  MyHealth -= dmg;
  BiteGrace = BITE_GRACE;
  RegenDelay = REGEN_WAIT;
  Wounded = TRUE;

  AddElements(PlayerX, PlayerY + HeadY * 0.5f, PlayerZ, 1, 45);   // partBlood
  AddMessage("You are bitten!");

  float dx = PlayerX - cptr->pos.x, dz = PlayerZ - cptr->pos.z;
  float l = (float)sqrt(dx*dx + dz*dz);
  if (l > 1.f) { PlayerX += dx / l * 220.f; PlayerZ += dz / l * 220.f; }
  return TRUE;
}


float Hunter_RegenRate()
{
  if (!Wounded) return REGEN_NORMAL;
  if (MyHealth >= MAX_HEALTH) { Wounded = FALSE; return REGEN_NORMAL; }
  return RegenDelay > 0 ? 0.f : REGEN_WOUND;
}
