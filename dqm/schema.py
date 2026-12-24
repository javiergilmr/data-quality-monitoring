"""Data contract: the structure the source system promises to deliver."""
from dataclasses import dataclass, field

FIRST_DAY, LAST_DAY, LAST_CAMPAIGN_DAY, LAST_WEEK = 1, 711, 719, 102


def week_of(day):
    return (day + 8) // 7


@dataclass(frozen=True)
class Table:
    columns: tuple
    key: tuple                                      # business key (grain)
    ints: tuple = ()
    decimals: tuple = ()
    required: tuple = ()
    days: dict = field(default_factory=dict)        # column -> (min, max)
    weeks: tuple = ()
    categories: tuple = ()                          # domains come from contract.json
    refs: dict = field(default_factory=dict)        # column -> (parent table, parent column)
    optional: tuple = ()                            # columns whose absence breaks no key or KPI
    fact: bool = False                              # facts quarantine bad rows; dimensions blank bad cells
    partition: tuple = ()                           # grain of the delivery control totals


DEMOGRAPHIC_CATEGORIES = ("classification_1", "classification_2", "classification_3", "HOMEOWNER_DESC",
                          "classification_5", "classification_4", "KID_CATEGORY_DESC")

TABLES = {
    "product": Table(
        columns=("PRODUCT_ID", "MANUFACTURER", "DEPARTMENT", "BRAND", "COMMODITY_DESC",
                 "SUB_COMMODITY_DESC", "CURR_SIZE_OF_PRODUCT"),
        key=("PRODUCT_ID",), ints=("PRODUCT_ID", "MANUFACTURER"),
        required=("PRODUCT_ID", "MANUFACTURER", "DEPARTMENT", "BRAND", "COMMODITY_DESC"),
        categories=("DEPARTMENT", "BRAND", "COMMODITY_DESC", "SUB_COMMODITY_DESC"),
        optional=("CURR_SIZE_OF_PRODUCT", "MANUFACTURER")),
    "campaign_desc": Table(
        columns=("DESCRIPTION", "CAMPAIGN", "START_DAY", "END_DAY"),
        key=("CAMPAIGN",), ints=("CAMPAIGN", "START_DAY", "END_DAY"),
        required=("DESCRIPTION", "CAMPAIGN", "START_DAY", "END_DAY"),
        days={"START_DAY": (FIRST_DAY, LAST_CAMPAIGN_DAY), "END_DAY": (FIRST_DAY, LAST_CAMPAIGN_DAY)},
        categories=("DESCRIPTION",)),
    "campaign_table": Table(
        columns=("DESCRIPTION", "household_key", "CAMPAIGN"),
        key=("household_key", "CAMPAIGN"), ints=("household_key", "CAMPAIGN"),
        required=("DESCRIPTION", "household_key", "CAMPAIGN"), categories=("DESCRIPTION",),
        refs={"CAMPAIGN": ("campaign_desc", "CAMPAIGN")}, optional=("DESCRIPTION",)),
    "coupon": Table(
        columns=("COUPON_UPC", "PRODUCT_ID", "CAMPAIGN"),
        key=("COUPON_UPC", "PRODUCT_ID", "CAMPAIGN"), ints=("COUPON_UPC", "PRODUCT_ID", "CAMPAIGN"),
        required=("COUPON_UPC", "PRODUCT_ID", "CAMPAIGN"),
        refs={"PRODUCT_ID": ("product", "PRODUCT_ID"), "CAMPAIGN": ("campaign_desc", "CAMPAIGN")}),
    "coupon_redempt": Table(
        columns=("household_key", "DAY", "COUPON_UPC", "CAMPAIGN"),
        key=("household_key", "DAY", "COUPON_UPC", "CAMPAIGN"),
        ints=("household_key", "DAY", "COUPON_UPC", "CAMPAIGN"),
        required=("household_key", "DAY", "COUPON_UPC", "CAMPAIGN"),
        days={"DAY": (FIRST_DAY, LAST_CAMPAIGN_DAY)},
        refs={"COUPON_UPC": ("coupon", "COUPON_UPC"), "CAMPAIGN": ("campaign_desc", "CAMPAIGN")}, fact=True),
    "hh_demographic": Table(
        columns=DEMOGRAPHIC_CATEGORIES + ("household_key",),
        key=("household_key",), ints=("household_key",),
        required=DEMOGRAPHIC_CATEGORIES + ("household_key",), categories=DEMOGRAPHIC_CATEGORIES),
    "transaction_data": Table(
        columns=("household_key", "BASKET_ID", "DAY", "PRODUCT_ID", "QUANTITY", "SALES_VALUE", "STORE_ID",
                 "RETAIL_DISC", "TRANS_TIME", "WEEK_NO", "COUPON_DISC", "COUPON_MATCH_DISC"),
        key=("BASKET_ID", "PRODUCT_ID"),
        ints=("household_key", "BASKET_ID", "DAY", "PRODUCT_ID", "QUANTITY", "STORE_ID", "WEEK_NO"),
        decimals=("SALES_VALUE", "RETAIL_DISC", "COUPON_DISC", "COUPON_MATCH_DISC"),
        required=("household_key", "BASKET_ID", "DAY", "PRODUCT_ID", "QUANTITY", "SALES_VALUE", "STORE_ID",
                  "RETAIL_DISC", "TRANS_TIME", "WEEK_NO", "COUPON_DISC", "COUPON_MATCH_DISC"),
        days={"DAY": (FIRST_DAY, LAST_DAY)}, weeks=("WEEK_NO",),
        refs={"PRODUCT_ID": ("product", "PRODUCT_ID")},
        optional=("TRANS_TIME", "COUPON_MATCH_DISC", "COUPON_DISC"), fact=True, partition=("DAY", "STORE_ID")),
    "causal_data": Table(
        columns=("PRODUCT_ID", "STORE_ID", "WEEK_NO", "display", "mailer"),
        key=("PRODUCT_ID", "STORE_ID", "WEEK_NO"), ints=("PRODUCT_ID", "STORE_ID", "WEEK_NO"),
        required=("PRODUCT_ID", "STORE_ID", "WEEK_NO", "display", "mailer"), weeks=("WEEK_NO",),
        categories=("display", "mailer"), refs={"PRODUCT_ID": ("product", "PRODUCT_ID")},
        optional=("mailer",), fact=True, partition=("WEEK_NO", "STORE_ID")),
}
