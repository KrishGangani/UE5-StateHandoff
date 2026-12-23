// P09 StateHandoff (showcase) - the full actor of one Showcase walker. Media only.

#pragma once

#include "GameFramework/Actor.h"
#include "SHShowcaseWalker.generated.h"

class UAnimSequence;
class UMaterialInterface;
class UPointLightComponent;
class USHAgentStateComponent;
class USkeletalMesh;
class USkeletalMeshComponent;

/** How one kind of walker looks as a full actor. */
USTRUCT()
struct FSHShowcaseLook
{
	GENERATED_BODY()

	UPROPERTY(EditAnywhere, Category = "Look")
	TObjectPtr<USkeletalMesh> Mesh;

	/** One per material slot of the mesh; an empty entry keeps the mesh's own. */
	UPROPERTY(EditAnywhere, Category = "Look")
	TArray<TObjectPtr<UMaterialInterface>> Materials;
};

/**
 * The near version of a walker: an animated mannequin, its lantern's light and the same state component the benchmark's
 * actors carry (USHAgentStateComponent), which is what StateHandoff restores into and captures from. The director owns
 * a pool of these and moves them; the actor decides nothing.
 */
UCLASS(NotBlueprintable, Transient)
class ASHShowcaseWalker : public AActor
{
	GENERATED_BODY()

public:
	ASHShowcaseWalker();

	/** Shows the actor as this kind of walker. */
	void Dress(const FSHShowcaseLook& Look, UAnimSequence* Walk);

	/** What a freshly spawned actor holds: every channel at its defaults, version 0. */
	void ResetState();

	/** Hides the actor and stops its work until it is dressed again. */
	void Retire();

	/** Pose of the walk cycle, 0..1. */
	void SetWalkPhase(float Phase);

	/** The lantern's light. Black switches it off. */
	void SetLantern(const FVector& WorldLocation, const FLinearColor& Color, float Candelas, float RadiusCm, bool bShadows);

	USHAgentStateComponent& GetState() const { return *State; }

	/**
	 * Puts a mannequin component into one pose of a sequence at once, without a running game: the scene script uses it
	 * to copy the poses of the cheap far version. Root motion is taken out of the pose, as when walking.
	 */
	UFUNCTION(BlueprintCallable, Category = "Showcase")
	static void PoseNow(USkeletalMeshComponent* Component, UAnimSequence* Sequence, float Seconds);

private:
	UPROPERTY(VisibleAnywhere, Category = "Showcase")
	TObjectPtr<USkeletalMeshComponent> Body;

	UPROPERTY(VisibleAnywhere, Category = "Showcase")
	TObjectPtr<UPointLightComponent> Light;

	UPROPERTY(VisibleAnywhere, Category = "Showcase")
	TObjectPtr<USHAgentStateComponent> State;

	float WalkSeconds = 1.f;
	bool bFresh = false;
};
