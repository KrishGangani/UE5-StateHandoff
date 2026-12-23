// P09 StateHandoff (showcase) - ASHShowcaseDirector.

#include "SHShowcaseDirector.h"

#include "Animation/AnimSequence.h"
#include "Camera/CameraComponent.h"
#include "CanvasItem.h"
#include "Components/InstancedStaticMeshComponent.h"
#include "Debug/DebugDrawService.h"
#include "Engine/Canvas.h"
#include "Engine/Engine.h"
#include "Engine/Font.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include "MassActorSubsystem.h"
#include "MassEntityManager.h"
#include "MassEntitySubsystem.h"
#include "MassRepresentationFragments.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"
#include "SHAgentStateComponent.h"
#include "SHInvariantChecker.h"
#include "SHStateHandoff.h"
#include "SHStateRouter.h"
#include "UObject/ConstructorHelpers.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME(SHShowcaseDirector)

DEFINE_LOG_CATEGORY_STATIC(LogSHShowcase, Log, All);

namespace SHShowcase
{
	constexpr float FootSizeCm = 420.f;             // the plane under a walker: its health ring and the pool of lantern light
	constexpr float FootHeightCm = 1.4f;            // above the ground: markings must not fight with it for depth
	constexpr float RingHeightCm = 2.2f;
	constexpr float RingPlaneScale = 2.2f;          // the ring's plane, in radii: room for the soft light on both sides
	constexpr float CurtainHeightCm = 260.f;
	constexpr float PoleRadiusCm = 1.1f;
	constexpr float PoleTopCm = 96.f;               // above the upper spine
	constexpr float PoleBottomCm = 34.f;            // below it
	constexpr float PoleBackCm = 27.f;              // behind it
	constexpr float ArmCm = 17.f;
	constexpr float LanternHangCm = 33.f;           // from the arm down to the lantern's base
	constexpr float HatRadiusCm = 27.f;
	constexpr float HatHeightCm = 17.f;
	constexpr float HatLiftCm = 11.f;               // the brim above the head bone, which is at the base of the skull
	constexpr float GlowSeconds = 0.9f;
	constexpr int32 FootData = 8;
}

ASHShowcaseDirector::ASHShowcaseDirector()
{
	// After the PrePhysics phase of this frame, in which USHHandoffProcessor has answered the switches made below on the
	// frame before.
	PrimaryActorTick.bCanEverTick = true;
	PrimaryActorTick.TickGroup = TG_PostPhysics;

	Camera = CreateDefaultSubobject<UCameraComponent>(TEXT("Camera"));
	RootComponent = Camera;
	Camera->SetFieldOfView(62.f);

	Lanterns = AddInstances(TEXT("Lanterns"), 3);
	Baskets = AddInstances(TEXT("Baskets"), 0);
	Hats = AddInstances(TEXT("Hats"), 0);
	Poles = AddInstances(TEXT("Poles"), 0);
	Feet = AddInstances(TEXT("Feet"), SHShowcase::FootData);
	Feet->SetCastShadow(false);
	Feet->SetStaticMesh(ConstructorHelpers::FObjectFinder<UStaticMesh>(TEXT("/Engine/BasicShapes/Plane.Plane")).Object);
	Hats->SetStaticMesh(ConstructorHelpers::FObjectFinder<UStaticMesh>(TEXT("/Engine/BasicShapes/Cone.Cone")).Object);
	Poles->SetStaticMesh(ConstructorHelpers::FObjectFinder<UStaticMesh>(TEXT("/Engine/BasicShapes/Cylinder.Cylinder")).Object);

	const auto AddMarking = [this](const TCHAR* Name, UStaticMesh* Mesh)
	{
		UStaticMeshComponent* Marking = CreateDefaultSubobject<UStaticMeshComponent>(Name);
		Marking->SetupAttachment(RootComponent);
		Marking->SetUsingAbsoluteLocation(true);
		Marking->SetUsingAbsoluteRotation(true);
		Marking->SetUsingAbsoluteScale(true);
		Marking->SetStaticMesh(Mesh);
		Marking->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		Marking->SetCastShadow(false);
		Marking->bAffectDistanceFieldLighting = false;
		return Marking;
	};
	Ring = AddMarking(TEXT("Ring"), Feet->GetStaticMesh());
	Curtain = AddMarking(TEXT("Curtain"), Poles->GetStaticMesh());
}

UInstancedStaticMeshComponent* ASHShowcaseDirector::AddInstances(const TCHAR* Name, const int32 NumCustomData)
{
	// In the constructor a default subobject; afterwards (the far meshes, whose number the scene decides) a run-time component.
	UInstancedStaticMeshComponent* Instances = HasAnyFlags(RF_NeedInitialization)
		? CreateDefaultSubobject<UInstancedStaticMeshComponent>(Name)
		: NewObject<UInstancedStaticMeshComponent>(this, Name);
	Instances->SetupAttachment(RootComponent);
	Instances->SetUsingAbsoluteLocation(true);       // instance transforms are world transforms, wherever the camera goes
	Instances->SetUsingAbsoluteRotation(true);
	Instances->SetUsingAbsoluteScale(true);
	Instances->SetMobility(EComponentMobility::Movable);
	Instances->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	Instances->SetCanEverAffectNavigation(false);
	Instances->bAffectDistanceFieldLighting = false;     // they move every frame: the global distance field would be rebuilt around them
	Instances->SetNumCustomDataFloats(NumCustomData);
	return Instances;
}

void ASHShowcaseDirector::BeginPlay()
{
	Super::BeginPlay();

	UMassEntitySubsystem* EntitySubsystem = GetWorld()->GetSubsystem<UMassEntitySubsystem>();
	USHStateHandoffSubsystem* Handoff = GetWorld()->GetSubsystem<USHStateHandoffSubsystem>();
	const bool bArt = !Looks.IsEmpty() && FarBodies.Num() == Looks.Num() && WalkAnim && AlertColors.Num() == SHDemo::MaxAlert;
	if (!EntitySubsystem || !Handoff || !bArt
		|| !Handoff->RegisterChannels(USHAgentStateComponent::StaticClass(), { TEXT("Health"), TEXT("Cooldown"), TEXT("Memory"), TEXT("Reservation") }))
	{
		UE_LOG(LogSHShowcase, Error, TEXT("The Showcase can't start: Mass, the channels or the scene's art are missing."));
		SetActorTickEnabled(false);
		return;
	}

	Lanterns->SetStaticMesh(LanternMesh);
	for (int32 Slot = 0; Slot < LanternMaterials.Num(); ++Slot)
	{
		if (LanternMaterials[Slot])
		{
			Lanterns->SetMaterial(Slot, LanternMaterials[Slot]);
		}
	}
	Baskets->SetStaticMesh(BasketMesh);
	Hats->SetMaterial(0, HatMaterial);
	Poles->SetMaterial(0, PoleMaterial);
	Feet->SetMaterial(0, FootMaterial);
	for (int32 Body = 0; Body < FarBodies.Num(); ++Body)
	{
		for (int32 Phase = 0; Phase < FarBodies[Body].Phases.Num(); ++Phase)
		{
			UInstancedStaticMeshComponent* Far = AddInstances(*FString::Printf(TEXT("Far_%d_%d"), Body, Phase), 0);
			Far->SetStaticMesh(FarBodies[Body].Phases[Phase]);
			Far->SetMaterial(0, FarMaterial);
			Far->RegisterComponent();
			FarMeshes.Add(Far);
		}
	}

	RingInstance = Ring->CreateDynamicMaterialInstance(0, RingMaterial);
	CurtainInstance = Curtain->CreateDynamicMaterialInstance(0, CurtainMaterial);
	const float RingScale = ActorRadius * SHShowcase::RingPlaneScale / 100.f;
	Ring->SetWorldTransform(FTransform(FQuat::Identity, FVector(0, 0, SHShowcase::RingHeightCm), FVector(RingScale, RingScale, 1.f)));
	const float Diameter = 2.f * ActorRadius / 100.f;
	Curtain->SetWorldTransform(FTransform(FQuat::Identity, FVector(0, 0, 0.5f * SHShowcase::CurtainHeightCm), FVector(Diameter, Diameter, SHShowcase::CurtainHeightCm / 100.f)));

	MakeWalkers(EntitySubsystem->GetMutableEntityManager());

	const TCHAR* CommandLine = FCommandLine::Get();
	bLive = FParse::Param(CommandLine, TEXT("SHShowcaseLive"));
	if (bLive)
	{
		FParse::Value(CommandLine, TEXT("SHShowcaseSwitch="), SwitchSeconds);
		FParse::Value(CommandLine, TEXT("SHShowcaseShadows="), ShadowLanterns);
		bHandoff = false;
		DrawHandle = UDebugDrawService::Register(TEXT("Game"), FDebugDrawDelegate::CreateUObject(this, &ASHShowcaseDirector::DrawStatus));
	}
}

void ASHShowcaseDirector::EndPlay(const EEndPlayReason::Type EndPlayReason)
{
	UDebugDrawService::Unregister(DrawHandle);
	Super::EndPlay(EndPlayReason);
}

void ASHShowcaseDirector::MakeWalkers(FMassEntityManager& EntityManager)
{
	// Exactly the parts of a benchmark entity that the hand-off and the router use. No LOD, no visualisation fragments:
	// Mass's own representation processors don't match these entities, the director chooses the representation.
	const FMassArchetypeHandle Archetype = EntityManager.CreateArchetype({
		FSHHealthState::StaticStruct(), FSHCooldownState::StaticStruct(), FSHMemoryState::StaticStruct(), FSHReservationState::StaticStruct(),
		FMassActorFragment::StaticStruct(), FMassRepresentationFragment::StaticStruct(), FSHHandoffFragment::StaticStruct(), FSHHandoffTag::StaticStruct() });

	// The same seed every time: every render and every take shows the same crowd.
	FRandomStream Stream(2309);
	const int32 Rows = FMath::DivideAndRoundUp(NumWalkers, Lanes);
	const double RowSpacing = PathLength / Rows;
	Walkers.SetNum(NumWalkers);
	for (int32 Index = 0; Index < NumWalkers; ++Index)
	{
		FWalker& Walker = Walkers[Index];
		Walker.Entity = EntityManager.CreateEntity(Archetype);
		const int32 Lane = Index % Lanes;
		// Every second lane half a row further on, and a jitter smaller than the spacing: nobody walks into anybody.
		Walker.Start = (Index / Lanes + (Lane % 2 ? 0.5 : 0.0)) * RowSpacing + Stream.FRandRange(-0.2f, 0.2f) * RowSpacing;
		Walker.Lane = (Lane - 0.5f * (Lanes - 1)) * LaneSpacing + Stream.FRandRange(-0.22f, 0.22f) * LaneSpacing;
		Walker.Look = Stream.RandHelper(Looks.Num());
		Walker.Phase = Stream.FRand();
		Walker.Alert = static_cast<uint8>(1 + Stream.RandHelper(SHDemo::MaxAlert));
		Walker.FirstHealth = FMath::RoundToFloat(Stream.FRandRange(25.f, 88.f));
		Walker.EventAt = Stream.FRandRange(-0.45f, 0.45f) * ActorRadius;
		const float Kind = Stream.FRand();
		Walker.EventAmount = Kind < 0.3f ? 22.f : Kind < 0.6f ? -30.f : 0.f;
	}
}

ASHShowcaseDirector::FPlace ASHShowcaseDirector::FindPlace(const FWalker& Walker) const
{
	FPlace Place;
	const double Travelled = Walker.Start + WalkSpeed * Time;
	Place.Lap = FMath::FloorToInt32(Travelled / PathLength);
	Place.Along = Travelled - Place.Lap * static_cast<double>(PathLength) - 0.5 * PathLength;
	const double Angle = Place.Along / PathBend;
	const FVector2D Forward = FVector2D(PathSway / PathBend * FMath::Cos(Angle), 1.0).GetSafeNormal();
	Place.Location = FVector(PathSway * FMath::Sin(Angle) + Forward.Y * Walker.Lane, Place.Along - Forward.X * Walker.Lane, 0.0);
	Place.Yaw = FMath::RadiansToDegrees(FMath::Atan2(Forward.Y, Forward.X));
	const double Cycles = Walker.Phase + Time * (WalkSpeed / ClipSpeed) / WalkAnim->GetPlayLength();
	Place.Phase = static_cast<float>(Cycles - FMath::FloorToDouble(Cycles));
	return Place;
}

FSHAgentView ASHShowcaseDirector::MakeView(FMassEntityManager& EntityManager, const FWalker& Walker) const
{
	FSHAgentView View;
	View.Health = &EntityManager.GetFragmentDataChecked<FSHHealthState>(Walker.Entity);
	View.Cooldown = &EntityManager.GetFragmentDataChecked<FSHCooldownState>(Walker.Entity);
	View.Memory = &EntityManager.GetFragmentDataChecked<FSHMemoryState>(Walker.Entity);
	View.Reservation = &EntityManager.GetFragmentDataChecked<FSHReservationState>(Walker.Entity);
	if (Walker.Actor)
	{
		View.ActorState = &Walker.Actor->GetState();
		View.bHandoffBound = EntityManager.GetFragmentDataChecked<FSHHandoffFragment>(Walker.Entity).BoundActor.Get() == Walker.Actor;
	}
	return View;
}

void ASHShowcaseDirector::Write(FMassEntityManager& EntityManager, FWalker& Walker, FSHWrite Change)
{
	Change.Version = ++Walker.Expected.Issued[static_cast<int32>(Change.Channel)];
	SHDemo::ApplyWrite(Walker.Expected.Get(Change.Channel), Change);
	SHDemo::ApplyWrite(SHRouter::Authoritative(bHandoffActive ? ESHConfig::SH : ESHConfig::B0, Change.Channel, MakeView(EntityManager, Walker)), Change);
}

void ASHShowcaseDirector::BeginLap(FMassEntityManager& EntityManager, FWalker& Walker)
{
	// Far outside the ring, or before the switch of a new cue: only the entity holds state here.
	Walker.Expected = FSHAgentState();
	EntityManager.GetFragmentDataChecked<FSHHealthState>(Walker.Entity) = FSHHealthState();
	EntityManager.GetFragmentDataChecked<FSHCooldownState>(Walker.Entity) = FSHCooldownState();
	EntityManager.GetFragmentDataChecked<FSHMemoryState>(Walker.Entity) = FSHMemoryState();
	EntityManager.GetFragmentDataChecked<FSHReservationState>(Walker.Entity) = FSHReservationState();
	FSHWrite Hurt;
	Hurt.Channel = ESHChannel::Health;
	Hurt.Type = ESHEventType::Damage;
	Hurt.Amount = 100.f - Walker.FirstHealth;
	Write(EntityManager, Walker, Hurt);
	for (int32 Level = 0; Level < Walker.Alert; ++Level)
	{
		FSHWrite Seen;
		Seen.Channel = ESHChannel::Memory;
		Seen.Type = ESHEventType::Perceive;
		Write(EntityManager, Walker, Seen);
	}
	Walker.bEventDone = Walker.EventAmount == 0.f;
}

void ASHShowcaseDirector::ReleaseActor(FMassEntityManager& EntityManager, FWalker& Walker)
{
	EntityManager.GetFragmentDataChecked<FMassActorFragment>(Walker.Entity).ResetNoHandleMapUpdate();
	Walker.Actor->Retire();
	FreeActors.Add(Walker.Actor);
	Walker.Actor = nullptr;
}

void ASHShowcaseDirector::Switch(FMassEntityManager& EntityManager, FWalker& Walker, const bool bInside)
{
	Walker.bInside = bInside;
	Walker.Glow = 1.f;
	++Switches;
	FMassRepresentationFragment& Representation = EntityManager.GetFragmentDataChecked<FMassRepresentationFragment>(Walker.Entity);
	Representation.PrevRepresentation = Representation.CurrentRepresentation;
	Representation.CurrentRepresentation = bInside ? EMassRepresentationType::HighResSpawnedActor : EMassRepresentationType::StaticMeshInstance;
	if (bInside && !Walker.Actor)
	{
		if (FreeActors.IsEmpty())
		{
			ASHShowcaseWalker* Made = GetWorld()->SpawnActor<ASHShowcaseWalker>();
			Actors.Add(Made);
			FreeActors.Add(Made);
		}
		Walker.Actor = FreeActors.Pop();
		Walker.Actor->ResetState();           // the state of an actor that was spawned this moment
		Walker.Actor->Dress(Looks[Walker.Look], WalkAnim);
		EntityManager.GetFragmentDataChecked<FMassActorFragment>(Walker.Entity).SetNoHandleMapUpdate(Walker.Entity, Walker.Actor, /*bInIsOwnedByMass*/ true);
	}
	// Leaving: with the hand-off the actor stays until the processor has captured it (Tick); without it, it goes at once.
	if (!bInside && Walker.Actor && !bHandoffActive)
	{
		ReleaseActor(EntityManager, Walker);
	}
}

void ASHShowcaseDirector::Restart(FMassEntityManager& EntityManager)
{
	bHandoffActive = bHandoff;
	for (FWalker& Walker : Walkers)
	{
		if (Walker.Actor)
		{
			ReleaseActor(EntityManager, Walker);
		}
		EntityManager.GetFragmentDataChecked<FSHHandoffFragment>(Walker.Entity).BoundActor = nullptr;
		EntityManager.GetFragmentDataChecked<FMassRepresentationFragment>(Walker.Entity).CurrentRepresentation = EMassRepresentationType::StaticMeshInstance;
		if (bHandoffActive)
		{
			EntityManager.AddTagToEntity(Walker.Entity, FSHHandoffTag::StaticStruct());
		}
		else
		{
			EntityManager.RemoveTagFromEntity(Walker.Entity, FSHHandoffTag::StaticStruct());   // B0: nothing moves the state
		}

		// Where this walker's story stands at this moment: its lap begins far away, then it may already have crossed the
		// ring, had its event inside, and left again.
		const FPlace Place = FindPlace(Walker);
		Walker.Lap = Place.Lap;
		Walker.bInside = false;
		Walker.Wrong = 0.f;
		BeginLap(EntityManager, Walker);
		if (Place.Along > Walker.EventAt && !Walker.bEventDone)
		{
			// The event of a walker that has passed it. The expected copy always has it. The entity's copy has it only with
			// the hand-off; in B0 the write went to an actor (inside: made again below; outside: gone with the actor).
			FSHWrite Change;
			Change.Channel = ESHChannel::Health;
			Change.Type = Walker.EventAmount > 0.f ? ESHEventType::Damage : ESHEventType::Heal;
			Change.Amount = FMath::Abs(Walker.EventAmount);
			Walker.bEventDone = true;
			const bool bInsideNow = Place.Location.Size2D() < ActorRadius;
			if (bHandoffActive || bInsideNow)
			{
				if (!bHandoffActive)
				{
					Switch(EntityManager, Walker, true);
				}
				Write(EntityManager, Walker, Change);
			}
			else
			{
				Change.Version = ++Walker.Expected.Issued[static_cast<int32>(ESHChannel::Health)];
				SHDemo::ApplyWrite(Walker.Expected.Health, Change);
			}
		}
	}
	UE_LOG(LogSHShowcase, Display, TEXT("Cue %d: %s, first frame at %.2f s, warm-up %.2f s"), CueSerial,
		bHandoffActive ? TEXT("StateHandoff") : TEXT("B0, no hand-off"), CueTime, WarmupSeconds);
}

bool ASHShowcaseDirector::IsWrong(const FWalker& Walker, const FSHAgentView& View) const
{
	for (int32 Index = 0; Index < static_cast<int32>(ESHChannel::Count); ++Index)
	{
		const ESHChannel Channel = static_cast<ESHChannel>(Index);
		if (FSHInvariantChecker::Classify(SHDemo::GetChannelStruct(Channel), Walker.Expected.Get(Channel),
			SHRouter::Authoritative(bHandoffActive ? ESHConfig::SH : ESHConfig::B0, Channel, View)) != ESHDivergence::None)
		{
			return true;
		}
	}
	return false;
}

void ASHShowcaseDirector::Tick(const float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	FMassEntityManager& EntityManager = GetWorld()->GetSubsystem<UMassEntitySubsystem>()->GetMutableEntityManager();

	Time += DeltaSeconds;
	if (bLive)
	{
		LiveTime += DeltaSeconds;
		UpdateLive();
	}
	const bool bNewCue = CueSerial != LastCueSerial;
	const bool bRestart = bNewCue || bHandoff != bHandoffActive;   // a live take changes over at the same moment of the procession
	if (bNewCue)
	{
		LastCueSerial = CueSerial;
		Time = CueTime - WarmupSeconds;
	}
	if (bRestart)
	{
		Restart(EntityManager);
	}

	for (FWalker& Walker : Walkers)
	{
		// The processor ran earlier in this frame. An actor whose entity left the ring on the last frame is captured now.
		if (Walker.Actor && !Walker.bInside && !EntityManager.GetFragmentDataChecked<FSHHandoffFragment>(Walker.Entity).BoundActor.IsValid())
		{
			ReleaseActor(EntityManager, Walker);
		}
		const FPlace Place = FindPlace(Walker);
		if (Place.Lap != Walker.Lap)
		{
			Walker.Lap = Place.Lap;
			BeginLap(EntityManager, Walker);
		}
		const bool bInside = Place.Location.Size2D() < ActorRadius;
		if (bInside != Walker.bInside)
		{
			Switch(EntityManager, Walker, bInside);
		}
		if (!Walker.bEventDone && Place.Along > Walker.EventAt)
		{
			Walker.bEventDone = true;
			FSHWrite Change;
			Change.Channel = ESHChannel::Health;
			Change.Type = Walker.EventAmount > 0.f ? ESHEventType::Damage : ESHEventType::Heal;
			Change.Amount = FMath::Abs(Walker.EventAmount);
			Write(EntityManager, Walker, Change);
			Walker.Glow = 0.6f;
		}
		Walker.Glow = bRestart ? 0.f : Walker.Glow;
	}
	Switches = bRestart ? 0 : Switches;       // the walkers that start inside the ring did not cross it
	Draw(EntityManager, DeltaSeconds);
}

void ASHShowcaseDirector::SetCount(UInstancedStaticMeshComponent& Instances, const int32 Count)
{
	if (Instances.GetInstanceCount() < Count)
	{
		TArray<FTransform> New;
		New.Init(FTransform(FQuat::Identity, FVector::ZeroVector, FVector::ZeroVector), Count - Instances.GetInstanceCount());
		Instances.AddInstances(New, /*bShouldReturnIndices*/ false, /*bWorldSpace*/ true);
	}
}

void ASHShowcaseDirector::Draw(FMassEntityManager& EntityManager, const float DeltaSeconds)
{
	const int32 Count = Walkers.Num();
	const FTransform Hidden(FQuat::Identity, FVector(0, 0, -5000.0), FVector::ZeroVector);
	TArray<FTransform> LanternPlaces, BasketPlaces, HatPlaces, PolePlaces, FootPlaces;
	LanternPlaces.SetNum(Count);
	BasketPlaces.SetNum(Count);
	HatPlaces.SetNum(Count);
	PolePlaces.SetNum(2 * Count);
	FootPlaces.SetNum(Count);
	TArray<TArray<FTransform>> FarPlaces;
	FarPlaces.SetNum(FarMeshes.Num());
	SetCount(*Lanterns, Count);
	SetCount(*Baskets, Count);
	SetCount(*Hats, Count);
	SetCount(*Poles, 2 * Count);
	SetCount(*Feet, Count);

	struct FLamp
	{
		ASHShowcaseWalker* Actor;
		FVector Location;
		FLinearColor Color;
		double Distance;
	};
	TArray<FLamp> Lamps;
	const APlayerController* PlayerController = GetWorld()->GetFirstPlayerController();
	const FVector Eye = PlayerController && PlayerController->PlayerCameraManager ? PlayerController->PlayerCameraManager->GetCameraLocation() : GetActorLocation();

	const FVector Basket = BasketOffset.GetLocation();
	WrongNow = 0;
	for (int32 Index = 0; Index < Count; ++Index)
	{
		FWalker& Walker = Walkers[Index];
		const FPlace Place = FindPlace(Walker);
		const FTransform Frame(FRotator(0.0, Place.Yaw, 0.0), Place.Location);
		const FSHShowcaseFarBody& Far = FarBodies[Walker.Look];
		const int32 Phases = Far.Phases.Num();
		const int32 Phase = FMath::Min(static_cast<int32>(Place.Phase * Phases), Phases - 1);

		// The upper spine and the head at this moment of the walk, between the poses they were measured in: the same for both versions.
		const float Exact = Place.Phase * Phases - 0.5f;
		const int32 Before = (FMath::FloorToInt32(Exact) + Phases) % Phases;
		const float Between = Exact - FMath::FloorToFloat(Exact);
		const FVector Back = FMath::Lerp(Far.Backs[Before], Far.Backs[(Before + 1) % Phases], Between);
		const FVector Head = FMath::Lerp(Far.Heads[Before], Far.Heads[(Before + 1) % Phases], Between);

		if (Walker.bInside && Walker.Actor)
		{
			Walker.Actor->SetActorTransform(Frame);
			Walker.Actor->SetWalkPhase(Place.Phase);
		}
		else
		{
			// The mannequin's front is +Y, the walker's +X.
			FarPlaces[Walker.Look * Phases + Phase].Add(FTransform(FRotator(0.0, Place.Yaw - 90.0, 0.0), Place.Location));
			if (Walker.Actor)
			{
				Walker.Actor->Retire();          // its entity is a mesh now; the actor waits one frame for the capture
			}
		}

		// What this walker's game sees, through the router's rule.
		const FSHAgentView View = MakeView(EntityManager, Walker);
		const ESHConfig Config = bHandoffActive ? ESHConfig::SH : ESHConfig::B0;
		const FSHHealthState& Health = static_cast<const FSHHealthState&>(SHRouter::Authoritative(Config, ESHChannel::Health, View));
		const uint8 Alert = static_cast<const FSHMemoryState&>(SHRouter::Authoritative(Config, ESHChannel::Memory, View)).Alert;
		const FLinearColor Color = Alert > 0 ? AlertColors[Alert - 1] : FLinearColor::Black;
		const bool bWrong = IsWrong(Walker, View);
		WrongNow += bWrong ? 1 : 0;
		Walker.Wrong = FMath::FInterpTo(Walker.Wrong, bWrong ? 1.f : 0.f, DeltaSeconds, 8.f);
		Walker.Glow = FMath::Max(0.f, Walker.Glow - DeltaSeconds / SHShowcase::GlowSeconds);

		// The basket on the back, the pole in it, the arm at its top and the lantern under the arm.
		const FVector PoleFoot = Back + FVector(-SHShowcase::PoleBackCm, 0, -SHShowcase::PoleBottomCm);
		const FVector PoleTop = Back + FVector(-SHShowcase::PoleBackCm, 0, SHShowcase::PoleTopCm);
		const FVector Hang = PoleTop + FVector(-SHShowcase::ArmCm + 2.f, 0, -2.f);
		const float Thin = SHShowcase::PoleRadiusCm / 50.f;
		HatPlaces[Index] = FTransform(FQuat::Identity, Head + FVector(2.0, 0, SHShowcase::HatLiftCm + 0.5f * SHShowcase::HatHeightCm),
			FVector(SHShowcase::HatRadiusCm / 50.f, SHShowcase::HatRadiusCm / 50.f, SHShowcase::HatHeightCm / 100.f)) * Frame;
		BasketPlaces[Index] = BasketOffset * FTransform(Back) * Frame;
		PolePlaces[2 * Index] = FTransform(FQuat::Identity, 0.5 * (PoleFoot + PoleTop), FVector(Thin, Thin, (PoleTop.Z - PoleFoot.Z) / 100.f)) * Frame;
		PolePlaces[2 * Index + 1] = FTransform(FRotator(90.0, 0.0, 0.0), PoleTop + FVector(-0.5f * SHShowcase::ArmCm + 1.f, 0, -1.f),
			FVector(Thin, Thin, (SHShowcase::ArmCm + 3.f) / 100.f)) * Frame;
		LanternPlaces[Index] = FTransform(FQuat::Identity, Hang - FVector(0, 0, SHShowcase::LanternHangCm), FVector(LanternScale)) * Frame;
		const FVector Flame = LanternPlaces[Index].TransformPosition(FVector(0, 0, 20.0));
		if (Walker.bInside && Walker.Actor)
		{
			Lamps.Add({ Walker.Actor, Flame, Color, FVector::DistSquared(Flame, Eye) });
		}
		const float LanternData[] = { Color.R, Color.G, Color.B };
		Lanterns->SetCustomData(Index, LanternData);

		FootPlaces[Index] = FTransform(FRotator(0.0, Place.Yaw, 0.0), Place.Location + FVector(0, 0, SHShowcase::FootHeightCm), FVector(SHShowcase::FootSizeCm / 100.f));
		const float FootData[SHShowcase::FootData] = { Color.R, Color.G, Color.B, Health.Current / Health.Max, MarkingStrength, Walker.Wrong, Walker.Glow,
			Walker.bInside ? 0.f : 1.f };
		Feet->SetCustomData(Index, FootData);
	}

	Lanterns->BatchUpdateInstancesTransforms(0, LanternPlaces, /*bWorldSpace*/ true, /*bMarkRenderStateDirty*/ true, /*bTeleport*/ true);
	Baskets->BatchUpdateInstancesTransforms(0, BasketPlaces, true, true, true);
	Hats->BatchUpdateInstancesTransforms(0, HatPlaces, true, true, true);
	Poles->BatchUpdateInstancesTransforms(0, PolePlaces, true, true, true);
	Feet->BatchUpdateInstancesTransforms(0, FootPlaces, true, true, true);
	for (int32 Mesh = 0; Mesh < FarMeshes.Num(); ++Mesh)
	{
		SetCount(*FarMeshes[Mesh], FarPlaces[Mesh].Num());
		while (FarPlaces[Mesh].Num() < FarMeshes[Mesh]->GetInstanceCount())
		{
			FarPlaces[Mesh].Add(Hidden);
		}
		if (!FarPlaces[Mesh].IsEmpty())
		{
			FarMeshes[Mesh]->BatchUpdateInstancesTransforms(0, FarPlaces[Mesh], true, true, true);
		}
	}

	Lamps.Sort([](const FLamp& A, const FLamp& B) { return A.Distance < B.Distance; });
	for (int32 Index = 0; Index < Lamps.Num(); ++Index)
	{
		Lamps[Index].Actor->SetLantern(Lamps[Index].Location, Lamps[Index].Color, LanternCandelas, LanternRadius, Index < ShadowLanterns);
	}
	RingInstance->SetScalarParameterValue(TEXT("Strength"), MarkingStrength);
	CurtainInstance->SetScalarParameterValue(TEXT("Strength"), MarkingStrength);
}

void ASHShowcaseDirector::UpdateLive()
{
	APlayerController* PlayerController = GetWorld()->GetFirstPlayerController();
	if (PlayerController && PlayerController->GetViewTarget() != this)
	{
		PlayerController->SetViewTarget(this);
	}
	const bool bAfter = LiveTime >= SwitchSeconds;
	if (bAfter && !bHandoff)
	{
		UE_LOG(LogSHShowcase, Display, TEXT("Live: StateHandoff on"));   // capture_gameplay.py reads its time
	}
	bHandoff = bAfter;
	const double Alpha = 0.5 - 0.5 * FMath::Cos(UE_DOUBLE_PI * LiveTime / LiveSeconds);
	const FVector Location = FMath::Lerp(LiveFrom, LiveTo, Alpha);
	SetActorLocationAndRotation(Location, (LiveLook - Location).Rotation());
}

void ASHShowcaseDirector::DrawStatus(UCanvas* Canvas, APlayerController* PlayerController)
{
	// The debug canvas belongs to no world; the player controller tells which world is being drawn.
	if (!Canvas || (PlayerController && PlayerController->GetWorld() != GetWorld()))
	{
		return;
	}
	const float Scale = Canvas->ClipY / 1080.f;
	const auto DrawLine = [Canvas, Scale](float X, float Y, const FString& Text, const FLinearColor& Color, float Size)
	{
		FCanvasTextItem Item(FVector2D(X, Y) * Scale, FText::FromString(Text), GEngine->GetLargeFont(), Color);
		Item.Scale = FVector2D(Size * Scale);
		Item.EnableShadow(FLinearColor(0.f, 0.f, 0.f, 0.8f));
		Canvas->DrawItem(Item);
	};
	FCanvasTileItem Panel(FVector2D(36.f, 846.f) * Scale, FVector2D(690.f, 198.f) * Scale, FLinearColor(0.f, 0.f, 0.f, 0.55f));
	Panel.BlendMode = SE_BLEND_Translucent;
	Canvas->DrawItem(Panel);
	const FLinearColor White(0.95f, 0.95f, 0.95f);
	DrawLine(60.f, 868.f, bHandoffActive ? TEXT("STATEHANDOFF: STATE MOVES AT THE SWITCH") : TEXT("B0: STATE LIVES ON THE ACTOR, NO HAND-OFF"),
		bHandoffActive ? FLinearColor(0.45f, 0.78f, 1.f) : FLinearColor(1.f, 0.42f, 0.36f), 1.7f);
	DrawLine(60.f, 918.f, FString::Printf(TEXT("Switches between mesh and actor so far: %d"), Switches), White, 1.3f);
	DrawLine(60.f, 953.f, FString::Printf(TEXT("Walkers whose state is wrong now: %d"), WrongNow), WrongNow ? FLinearColor(1.f, 0.35f, 0.25f) : White, 1.3f);
	DrawLine(60.f, 1001.f, FString::Printf(TEXT("%d walkers. Live values of this run, illustrative; results are in the benchmark."), Walkers.Num()),
		FLinearColor(0.8f, 0.8f, 0.8f), 1.0f);
}
