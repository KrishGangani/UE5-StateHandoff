// P09 StateHandoff (showcase) - ASHShowcaseWalker.

#include "SHShowcaseWalker.h"

#include "Animation/AnimInstance.h"
#include "Animation/AnimSequence.h"
#include "Components/PointLightComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "Engine/SkeletalMesh.h"
#include "SHAgentStateComponent.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME(SHShowcaseWalker)

ASHShowcaseWalker::ASHShowcaseWalker()
{
	PrimaryActorTick.bCanEverTick = false;   // the director moves it

	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
	Body = CreateDefaultSubobject<USkeletalMeshComponent>(TEXT("Body"));
	Body->SetupAttachment(RootComponent);
	Body->SetRelativeRotation(FRotator(0.f, -90.f, 0.f));   // the mannequin's front is +Y
	Body->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	Body->SetGenerateOverlapEvents(false);
	Body->SetCanEverAffectNavigation(false);
	Body->VisibilityBasedAnimTickOption = EVisibilityBasedAnimTickOption::AlwaysTickPoseAndRefreshBones;

	Light = CreateDefaultSubobject<UPointLightComponent>(TEXT("Lantern"));
	Light->SetupAttachment(RootComponent);
	Light->SetIntensityUnits(ELightUnits::Candelas);
	Light->SetSourceRadius(6.f);
	Light->SetVisibility(false);

	State = CreateDefaultSubobject<USHAgentStateComponent>(TEXT("State"));
}

void ASHShowcaseWalker::Dress(const FSHShowcaseLook& Look, UAnimSequence* Walk)
{
	if (Body->GetSkeletalMeshAsset() != Look.Mesh)
	{
		Body->SetSkeletalMeshAsset(Look.Mesh);
	}
	for (int32 Slot = 0; Slot < Look.Materials.Num(); ++Slot)
	{
		if (Look.Materials[Slot])
		{
			Body->SetMaterial(Slot, Look.Materials[Slot]);
		}
	}
	Body->PlayAnimation(Walk, /*bLooping*/ true);
	Body->SetPlayRate(0.f);                          // the director sets the position of every frame (SetWalkPhase)
	if (UAnimInstance* Instance = Body->GetAnimInstance())
	{
		Instance->SetRootMotionMode(ERootMotionMode::IgnoreRootMotion);   // the director moves the actor, not the clip
	}
	WalkSeconds = Walk ? Walk->GetPlayLength() : 1.f;
	bFresh = true;
	SetActorHiddenInGame(false);
	Body->SetComponentTickEnabled(true);
}

void ASHShowcaseWalker::ResetState()
{
	State->Health = FSHHealthState();
	State->Cooldown = FSHCooldownState();
	State->Memory = FSHMemoryState();
	State->Reservation = FSHReservationState();
}

void ASHShowcaseWalker::Retire()
{
	SetActorHiddenInGame(true);
	Body->SetComponentTickEnabled(false);
	Light->SetVisibility(false);
}

void ASHShowcaseWalker::SetWalkPhase(const float Phase)
{
	Body->SetPosition(Phase * WalkSeconds, /*bFireNotifies*/ false);
	if (bFresh)
	{
		// The component has already had its tick of this frame: without this the actor would stand one frame in its bind pose.
		bFresh = false;
		Body->TickAnimation(0.f, /*bNeedsValidRootMotion*/ false);
		Body->RefreshBoneTransforms();
	}
}

void ASHShowcaseWalker::SetLantern(const FVector& WorldLocation, const FLinearColor& Color, const float Candelas, const float RadiusCm, const bool bShadows)
{
	const bool bLit = Color.GetMax() > 0.f && Candelas > 0.f;
	Light->SetVisibility(bLit);
	if (bLit)
	{
		Light->SetWorldLocation(WorldLocation);
		Light->SetLightColor(Color);
		Light->SetIntensity(Candelas);
		Light->SetAttenuationRadius(RadiusCm);
		Light->SetCastShadows(bShadows);
	}
}

void ASHShowcaseWalker::PoseNow(USkeletalMeshComponent* Component, UAnimSequence* Sequence, const float Seconds)
{
	if (!Component || !Sequence)
	{
		return;
	}
	Component->PlayAnimation(Sequence, /*bLooping*/ false);
	if (UAnimInstance* Instance = Component->GetAnimInstance())
	{
		Instance->SetRootMotionMode(ERootMotionMode::IgnoreRootMotion);
	}
	Component->SetPosition(Seconds, /*bFireNotifies*/ false);
	Component->TickAnimation(0.f, /*bNeedsValidRootMotion*/ false);
	Component->RefreshBoneTransforms();
}
