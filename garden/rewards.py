from .models import Pet, PetGrowth, RewardPolicy, RuleError, require


def page(qs, d):
    try:
        n = int(d.get("page", 1))
        size = int(d.get("size", 20))
    except ValueError:
        raise RuleError("请检查分页参数", 400)
    require(1 <= n <= 1000000 and 1 <= size <= 50, "请检查页码和每页条数", 400)
    return {"items": list(qs[(n - 1) * size : n * size]), "count": qs.count()}


def wardrobe(u):
    pet = Pet.objects.filter(owner=u).first()
    return {
        "slots": RewardPolicy.slots,
        "labels": {k: spec[1] for k, spec in RewardPolicy.catalog.items()},
        "equipped": pet.equipped() if pet else {},
        "prices": RewardPolicy.prices,
        "owned": list(
            PetGrowth(u)
            .entries.filter(item__isnull=False)
            .values_list("item", flat=True)
        ),
        "outfit": pet.outfit if pet else None,
    }


def rewards(u, route, d):
    if route == "GET me/rewards":
        return page(
            PetGrowth(u)
            .entries.order_by("-created", "-id")
            .values(
                "id",
                "created",
                "task_id",
                "item",
                "original_id",
                "stars",
                "xp",
                "policy",
            ),
            d,
        )
    if route == "GET me/wardrobe":
        return wardrobe(u)
    if route == "POST me/purchases":
        RewardPolicy.purchase(u, d.get("item"))
        return wardrobe(u)
    if route == "PUT me/outfit":
        item = d.get("item")
        pet = Pet.objects.filter(owner=u).first()
        require(pet, "请先选择宠物")
        pet.dress(item, wardrobe(u)["owned"], remove=d.get("remove") is True)
        return wardrobe(u)
    if route == "GET me/pet":
        return dict(
            wardrobe(u),
            growth=PetGrowth(u).summary(),
            kind=Pet.objects.filter(owner=u).values_list("kind", flat=True).first(),
        )
