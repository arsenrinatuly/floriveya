TEST_BUYER_PHONE = "+77000000001"
TEST_SELLER_PHONE = "+77000000002"
SHARED_TEST_HANDLES = frozenset((TEST_BUYER_PHONE, TEST_SELLER_PHONE))

REHEARSAL_BUYER_PHONE = "+77000000010"
REHEARSAL_SELLERS = {
    "tigo_flowers_astana": "+77000000011",
    "tessa_flowerss": "+77000000012",
    "ss_flowers_astana": "+77000000013",
    "flowers_astana_rose": "+77000000014",
    "zhanflowers.ast": "+77000000015",
}
REHEARSAL_SELLER_PHONES = frozenset(REHEARSAL_SELLERS.values())
REHEARSAL_HANDLES = REHEARSAL_SELLER_PHONES | {REHEARSAL_BUYER_PHONE}


def seller_order_scope(user):
    from django.db.models import Q

    rehearsal = Q(buyer__username=REHEARSAL_BUYER_PHONE)
    return Q(shop__owner=user) & (rehearsal if user.username in REHEARSAL_SELLER_PHONES else ~rehearsal)
