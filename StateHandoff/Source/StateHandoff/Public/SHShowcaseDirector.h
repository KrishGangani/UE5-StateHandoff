// P09 StateHandoff (showcase) - walks a lantern crowd through a ring of full actors and shows what each switch keeps. Media only.

#pragma once

#include "GameFramework/Actor.h"
#include "Mass/EntityHandle.h"
#include "SHDemoState.h"
#include "SHDemoTypes.h"
#include "SHShowcaseWalker.h"
#include "SHShowcaseDirector.generated.h"

class APlayerController;
class UCameraComponent;
class UCanvas;
class UInstancedStaticMeshComponent;
class UMaterialInstanceDynamic;
class USHStateHandoffSubsystem;
class UStaticMesh;
class UStaticMeshComponent;
struct FMassEntityManager;
struct FSHAgentView;

/** The cheap far version of one body: one static mesh per phase of the walk, and where its back and head are in each. */
USTRUCT()
struct FSHShowcaseFarBody
{
	GENERATED_BODY()

	UPROPERTY(EditAnywhere, Category = "Far")
	TArray<TObjectPtr<UStaticMesh>> Phases;

	/** The upper spine in the walker's frame (X forward), one per phase: the basket and the lantern pole hang on it. */
	UPROPERTY(EditAnywhere, Category = "Far")
	TArray<FVector> Backs;

	/** The head bone, measured the same way: the straw hat sits on it. */
	UPROPERTY(EditAnywhere, Category = "Far")
	TArray<FVector> Heads;
};

/**
 * The Showcase map holds exactly one. A procession walks along the shore on a fixed path. Inside a ring drawn on the
 * ground a walker is a full actor (an animated mannequin with the benchmark's state component); outside it is an
 * instance of a cheap low-polygon mesh, and only its Mass entity exists. Crossing the ring is the switch.
 *
 * What is the project's own code here, unchanged:
 *  - every walker is a Mass entity with the demo's four state channels and StateHandoff's fragment and tag;
 *  - USHHandoffProcessor moves the state at the switch (USHStateHandoffSubsystem, reflection over the same channels);
 *  - SHRouter decides which copy is read and written, SHDemo::ApplyWrite makes every write, FSHInvariantChecker compares
 *    each walker with its expected state.
 * What is not: Mass's own LOD and visualisation processors. The director makes the choice they would make (an actor
 * inside the ring, a mesh outside) and hands out pooled actors, so that every shot can be composed and repeated.
 * "Before" is configuration B0: the entities lose StateHandoff's tag, a fresh actor starts with default state, and its
 * writes are lost when it goes.
 *
 * What the viewer reads: the lantern's colour is the agent's AI memory (alert level 1..3; 0, the default, is a lantern
 * that is out), the ring at its feet is its health (100 %, the default, is a full ring), a red ring is a walker
 * whose state differs from the expected one.
 *
 * A Level Sequence keys the Interp properties; a new CueSerial starts the crowd at CueTime. Positions, poses and events
 * are functions of the time alone, so every render of a cue shows the same frames.
 *
 * Command line, for a live take:
 *   -SHShowcaseLive         use this actor's camera and draw the status lines
 *   -SHShowcaseSwitch=SEC   B0 until then, StateHandoff after it (20); 0 for a run with StateHandoff only
 *   -SHShowcaseShadows=N    lanterns that cast shadows (ShadowLanterns)
 * The live values are this run's own and illustrative; every result of the project comes from the benchmark batches.
 */
UCLASS()
class ASHShowcaseDirector : public AActor
{
	GENERATED_BODY()

public:
	ASHShowcaseDirector();

	//~ Begin AActor
	virtual void Tick(float DeltaSeconds) override;
	//~ End AActor

protected:
	//~ Begin AActor
	virtual void BeginPlay() override;
	virtual void EndPlay(const EEndPlayReason::Type EndPlayReason) override;
	//~ End AActor

	// --- Keyed by the Level Sequences ---
	UPROPERTY(EditAnywhere, Interp, Category = "Showcase")
	int32 CueSerial = 0;

	/** Time of the procession at the first frame shown (s). */
	UPROPERTY(EditAnywhere, Interp, Category = "Showcase")
	float CueTime = 0.f;

	/** How long the frames before the first one shown last (s). */
	UPROPERTY(EditAnywhere, Interp, Category = "Showcase")
	float WarmupSeconds = 0.f;

	/** False: B0, state on the actor and no hand-off. True: StateHandoff. */
	UPROPERTY(EditAnywhere, Interp, Category = "Showcase")
	bool bHandoff = true;

	/** Strength of the ring on the ground and of the health rings (0: none). */
	UPROPERTY(EditAnywhere, Interp, Category = "Showcase")
	float MarkingStrength = 1.f;

	// --- Set by the scene script ---
	/** Radius of the ring of full actors around this actor's place on the ground (cm). */
	UPROPERTY(EditAnywhere, Category = "Showcase|Layout")
	float ActorRadius = 1000.f;

	UPROPERTY(EditAnywhere, Category = "Showcase|Layout")
	int32 NumWalkers = 320;

	/** The path: Y runs along it, X = PathSway * sin(Y / PathBend). */
	UPROPERTY(EditAnywhere, Category = "Showcase|Layout")
	float PathLength = 18000.f;

	UPROPERTY(EditAnywhere, Category = "Showcase|Layout")
	float PathSway = 480.f;

	UPROPERTY(EditAnywhere, Category = "Showcase|Layout")
	float PathBend = 2300.f;

	UPROPERTY(EditAnywhere, Category = "Showcase|Layout")
	int32 Lanes = 4;

	UPROPERTY(EditAnywhere, Category = "Showcase|Layout")
	float LaneSpacing = 170.f;

	/** cm/s; the walk's play rate follows from the clip's own ground speed. */
	UPROPERTY(EditAnywhere, Category = "Showcase|Layout")
	float WalkSpeed = 130.f;

	UPROPERTY(EditAnywhere, Category = "Showcase|Layout")
	float ClipSpeed = 170.f;

	UPROPERTY(EditAnywhere, Category = "Showcase|Art")
	TArray<FSHShowcaseLook> Looks;

	/** One per look: the far version of the same body. */
	UPROPERTY(EditAnywhere, Category = "Showcase|Art")
	TArray<FSHShowcaseFarBody> FarBodies;

	UPROPERTY(EditAnywhere, Category = "Showcase|Art")
	TObjectPtr<UAnimSequence> WalkAnim;

	UPROPERTY(EditAnywhere, Category = "Showcase|Art")
	TObjectPtr<UMaterialInterface> FarMaterial;

	UPROPERTY(EditAnywhere, Category = "Showcase|Art")
	TObjectPtr<UStaticMesh> LanternMesh;

	UPROPERTY(EditAnywhere, Category = "Showcase|Art")
	TArray<TObjectPtr<UMaterialInterface>> LanternMaterials;

	UPROPERTY(EditAnywhere, Category = "Showcase|Art")
	float LanternScale = 0.55f;

	UPROPERTY(EditAnywhere, Category = "Showcase|Art")
	TObjectPtr<UStaticMesh> BasketMesh;

	UPROPERTY(EditAnywhere, Category = "Showcase|Art")
	FTransform BasketOffset;

	UPROPERTY(EditAnywhere, Category = "Showcase|Art")
	TObjectPtr<UMaterialInterface> PoleMaterial;

	UPROPERTY(EditAnywhere, Category = "Showcase|Art")
	TObjectPtr<UMaterialInterface> HatMaterial;

	UPROPERTY(EditAnywhere, Category = "Showcase|Art")
	TObjectPtr<UMaterialInterface> FootMaterial;

	UPROPERTY(EditAnywhere, Category = "Showcase|Art")
	TObjectPtr<UMaterialInterface> RingMaterial;

	UPROPERTY(EditAnywhere, Category = "Showcase|Art")
	TObjectPtr<UMaterialInterface> CurtainMaterial;

	/** Lantern colours for alert levels 1, 2 and 3. Level 0 is a lantern that is out. */
	UPROPERTY(EditAnywhere, Category = "Showcase|Art")
	TArray<FLinearColor> AlertColors;

	UPROPERTY(EditAnywhere, Category = "Showcase|Art")
	float LanternCandelas = 3.f;

	UPROPERTY(EditAnywhere, Category = "Showcase|Art")
	float LanternRadius = 520.f;

	/** How many of the actors' lanterns, nearest to the camera first, cast shadows. */
	UPROPERTY(EditAnywhere, Category = "Showcase|Art")
	int32 ShadowLanterns = 8;

	/** The live camera moves between these two places and back, looking at LiveLook (one way takes LiveSeconds). */
	UPROPERTY(EditAnywhere, Category = "Showcase|Live")
	FVector LiveFrom = FVector::ZeroVector;

	UPROPERTY(EditAnywhere, Category = "Showcase|Live")
	FVector LiveTo = FVector::ZeroVector;

	UPROPERTY(EditAnywhere, Category = "Showcase|Live")
	FVector LiveLook = FVector::ZeroVector;

	UPROPERTY(EditAnywhere, Category = "Showcase|Live")
	float LiveSeconds = 24.f;

private:
	/** One walker. Its state is not here: it is in its entity's fragments and, inside the ring, in its actor's component. */
	struct FWalker
	{
		FMassEntityHandle Entity;
		FSHAgentState Expected;        // the reference copy, written with the same writes
		ASHShowcaseWalker* Actor = nullptr;
		double Start = 0.0;            // place on the path at time 0
		double EventAt = 0.0;          // where on the path it is hurt or healed
		int32 Lap = 0;
		int32 Look = 0;
		float Lane = 0.f;
		float Phase = 0.f;
		float EventAmount = 0.f;       // > 0 damage, < 0 healing, 0 none
		float FirstHealth = 100.f;
		uint8 Alert = 1;
		bool bEventDone = false;
		bool bInside = false;
		float Glow = 0.f;              // fades after a switch
		float Wrong = 0.f;             // eased towards 1 while the state differs from the expected one
	};

	/** Where a walker is at the current time. */
	struct FPlace
	{
		FVector Location = FVector::ZeroVector;
		double Yaw = 0.0;
		double Along = 0.0;
		int32 Lap = 0;
		float Phase = 0.f;
	};

	void MakeWalkers(FMassEntityManager& EntityManager);
	void Restart(FMassEntityManager& EntityManager);
	FPlace FindPlace(const FWalker& Walker) const;

	/** The entity's and the actor's copies, as the benchmark's processors build them. */
	FSHAgentView MakeView(FMassEntityManager& EntityManager, const FWalker& Walker) const;

	/** One write, made on the expected copy and on the copy this configuration treats as the real one. */
	void Write(FMassEntityManager& EntityManager, FWalker& Walker, FSHWrite Change);

	/** The first state of a lap: the alert level and the health this walker brings with it. */
	void BeginLap(FMassEntityManager& EntityManager, FWalker& Walker);

	/** Mass's part: the representation inside and outside the ring, and which actor the entity has. */
	void Switch(FMassEntityManager& EntityManager, FWalker& Walker, bool bInside);
	void ReleaseActor(FMassEntityManager& EntityManager, FWalker& Walker);

	bool IsWrong(const FWalker& Walker, const FSHAgentView& View) const;
	void Draw(FMassEntityManager& EntityManager, float DeltaSeconds);
	void UpdateLive();
	void DrawStatus(UCanvas* Canvas, APlayerController* PlayerController);

	UInstancedStaticMeshComponent* AddInstances(const TCHAR* Name, int32 NumCustomData);
	static void SetCount(UInstancedStaticMeshComponent& Instances, int32 Count);

	UPROPERTY(VisibleAnywhere, Category = "Showcase")
	TObjectPtr<UCameraComponent> Camera;

	UPROPERTY(VisibleAnywhere, Category = "Showcase")
	TObjectPtr<UInstancedStaticMeshComponent> Lanterns;

	UPROPERTY(VisibleAnywhere, Category = "Showcase")
	TObjectPtr<UInstancedStaticMeshComponent> Baskets;

	UPROPERTY(VisibleAnywhere, Category = "Showcase")
	TObjectPtr<UInstancedStaticMeshComponent> Hats;

	UPROPERTY(VisibleAnywhere, Category = "Showcase")
	TObjectPtr<UInstancedStaticMeshComponent> Poles;

	UPROPERTY(VisibleAnywhere, Category = "Showcase")
	TObjectPtr<UInstancedStaticMeshComponent> Feet;

	/** The painted ring and the faint curtain of light above it. */
	UPROPERTY(VisibleAnywhere, Category = "Showcase")
	TObjectPtr<UStaticMeshComponent> Ring;

	UPROPERTY(VisibleAnywhere, Category = "Showcase")
	TObjectPtr<UStaticMeshComponent> Curtain;

	/** One component per far mesh, in the order body 0 phase 0, body 0 phase 1, ... */
	UPROPERTY(Transient)
	TArray<TObjectPtr<UInstancedStaticMeshComponent>> FarMeshes;

	UPROPERTY(Transient)
	TObjectPtr<UMaterialInstanceDynamic> RingInstance;

	UPROPERTY(Transient)
	TObjectPtr<UMaterialInstanceDynamic> CurtainInstance;

	/** Every actor made so far, and the ones that wait for an entity. */
	UPROPERTY(Transient)
	TArray<TObjectPtr<ASHShowcaseWalker>> Actors;

	UPROPERTY(Transient)
	TArray<TObjectPtr<ASHShowcaseWalker>> FreeActors;

	TArray<FWalker> Walkers;
	double Time = 0.0;
	int32 LastCueSerial = MIN_int32;
	bool bHandoffActive = true;

	// Live values.
	int32 Switches = 0;
	int32 WrongNow = 0;
	bool bLive = false;
	float SwitchSeconds = 20.f;
	double LiveTime = 0.0;
	FDelegateHandle DrawHandle;
};
