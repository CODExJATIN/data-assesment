from __future__ import annotations

from dataclasses import dataclass, field

HEADER = "ReturnHeader"
DATA = "ReturnData"

MAIN_FORM = {"990": "IRS990", "990EZ": "IRS990EZ", "990PF": "IRS990PF", "990T": "IRS990T"}

EXTRACTED_DOCUMENTS = {
    *MAIN_FORM.values(),
    "IRS990ScheduleA",
    "IRS990ScheduleD",
    "IRS990ScheduleI",
    "IRS990ScheduleJ",
    "IRS990ScheduleR",
    "IRS990TScheduleA",
}


@dataclass(frozen=True)
class Column:
    name: str
    kind: str
    paths: dict[str, str] = field(default_factory=dict)


def same(path: str, *forms: str) -> dict[str, str]:
    return {form: path for form in forms}


HEADER_COLUMNS = [
    Column("ein", "ein", same(f"{HEADER}/Filer/EIN", "*")),
    Column("return_type", "text", same(f"{HEADER}/ReturnTypeCd", "*")),
    Column("tax_year", "int", same(f"{HEADER}/TaxYr", "*")),
    Column("tax_period_begin", "date", same(f"{HEADER}/TaxPeriodBeginDt", "*")),
    Column("tax_period_end", "date", same(f"{HEADER}/TaxPeriodEndDt", "*")),
    Column("return_ts", "timestamp", same(f"{HEADER}/ReturnTs", "*")),
    Column("name", "text", same(f"{HEADER}/Filer/BusinessName/BusinessNameLine1Txt", "*")),
    Column("name_line2", "text", same(f"{HEADER}/Filer/BusinessName/BusinessNameLine2Txt", "*")),
    Column("name_control", "text", same(f"{HEADER}/Filer/BusinessNameControlTxt", "*")),
    Column("address_line1", "text", same(f"{HEADER}/Filer/USAddress/AddressLine1Txt", "*")),
    Column("city", "text", same(f"{HEADER}/Filer/USAddress/CityNm", "*")),
    Column("state", "text", same(f"{HEADER}/Filer/USAddress/StateAbbreviationCd", "*")),
    Column("country", "text", same(f"{HEADER}/Filer/ForeignAddress/CountryCd", "*")),
    Column("province", "text", same(f"{HEADER}/Filer/ForeignAddress/ProvinceOrStateNm", "*")),
    Column("foreign_postal_code", "text", same(f"{HEADER}/Filer/ForeignAddress/ForeignPostalCd", "*")),
    Column("preparer_firm_ein", "ein", same(f"{HEADER}/PreparerFirmGrp/PreparerFirmEIN", "*")),
    Column(
        "preparer_firm_name",
        "text",
        same(f"{HEADER}/PreparerFirmGrp/PreparerFirmName/BusinessNameLine1Txt", "*"),
    ),
]

FORM_COLUMNS = [
    Column(
        "website_raw",
        "text",
        {
            "990": "IRS990/WebsiteAddressTxt",
            "990EZ": "IRS990EZ/WebsiteAddressTxt",
            "990PF": "IRS990PF/StatementsRegardingActyGrp/WebsiteAddressTxt",
        },
    ),
    Column("formation_year", "int", {"990": "IRS990/FormationYr"}),
    Column("legal_domicile_state", "text", {"990": "IRS990/LegalDomicileStateCd"}),
    Column(
        "is_501c3",
        "bool",
        {
            "990": "IRS990/Organization501c3Ind",
            "990EZ": "IRS990EZ/Organization501c3Ind",
            "990PF": "IRS990PF/Organization501c3ExemptPFInd",
        },
    ),
    Column(
        "is_final_return",
        "bool",
        {
            "990": "IRS990/FinalReturnInd",
            "990EZ": "IRS990EZ/FinalReturnInd",
            "990PF": "IRS990PF/FinalReturnInd",
        },
    ),
]

PF_REV = "IRS990PF/AnalysisOfRevenueAndExpenses"
PF_BAL = "IRS990PF/Form990PFBalanceSheetsGrp"

MONEY_COLUMNS = [
    Column(
        "total_revenue",
        "amount",
        {
            "990": "IRS990/CYTotalRevenueAmt",
            "990EZ": "IRS990EZ/TotalRevenueAmt",
            "990PF": f"{PF_REV}/TotalRevAndExpnssAmt",
        },
    ),
    Column(
        "total_expenses",
        "amount",
        {
            "990": "IRS990/CYTotalExpensesAmt",
            "990EZ": "IRS990EZ/TotalExpensesAmt",
            "990PF": f"{PF_REV}/TotalExpensesRevAndExpnssAmt",
        },
    ),
    Column(
        "revenue_less_expenses",
        "amount",
        {
            "990": "IRS990/CYRevenuesLessExpensesAmt",
            "990EZ": "IRS990EZ/ExcessOrDeficitForYearAmt",
            "990PF": f"{PF_REV}/ExcessRevenueOverExpensesAmt",
        },
    ),
    Column(
        "contributions",
        "amount",
        {
            "990": "IRS990/CYContributionsGrantsAmt",
            "990EZ": "IRS990EZ/ContributionsGiftsGrantsEtcAmt",
            "990PF": f"{PF_REV}/ContriRcvdRevAndExpnssAmt",
        },
    ),
    Column(
        "program_service_revenue",
        "amount",
        {"990": "IRS990/CYProgramServiceRevenueAmt", "990EZ": "IRS990EZ/ProgramServiceRevenueAmt"},
    ),
    Column("investment_income", "amount", {"990": "IRS990/CYInvestmentIncomeAmt"}),
    Column("pf_net_investment_income", "amount", {"990PF": f"{PF_REV}/NetInvestmentIncomeAmt"}),
    Column(
        "grants_paid",
        "amount",
        {"990": "IRS990/CYGrantsAndSimilarPaidAmt", "990PF": f"{PF_REV}/ContriPaidRevAndExpnssAmt"},
    ),
    Column("salaries_benefits", "amount", {"990": "IRS990/CYSalariesCompEmpBnftPaidAmt"}),
    Column("fundraising_expense", "amount", {"990": "IRS990/CYTotalFundraisingExpenseAmt"}),
    Column(
        "program_expense",
        "amount",
        {
            "990": "IRS990/TotalFunctionalExpensesGrp/ProgramServicesAmt",
            "990EZ": "IRS990EZ/TotalProgramServiceExpensesAmt",
        },
    ),
    Column(
        "management_expense", "amount", {"990": "IRS990/TotalFunctionalExpensesGrp/ManagementAndGeneralAmt"}
    ),
    Column(
        "total_assets_boy",
        "amount",
        {
            "990": "IRS990/TotalAssetsBOYAmt",
            "990EZ": "IRS990EZ/Form990TotalAssetsGrp/BOYAmt",
            "990PF": f"{PF_BAL}/TotalAssetsBOYAmt",
        },
    ),
    Column(
        "total_assets_eoy",
        "amount",
        {
            "990": "IRS990/TotalAssetsEOYAmt",
            "990EZ": "IRS990EZ/Form990TotalAssetsGrp/EOYAmt",
            "990PF": f"{PF_BAL}/TotalAssetsEOYAmt",
        },
    ),
    Column(
        "total_liabilities_eoy",
        "amount",
        {
            "990": "IRS990/TotalLiabilitiesEOYAmt",
            "990EZ": "IRS990EZ/SumOfTotalLiabilitiesGrp/EOYAmt",
            "990PF": f"{PF_BAL}/TotalLiabilitiesEOYAmt",
        },
    ),
    Column(
        "net_assets_boy",
        "amount",
        {
            "990": "IRS990/NetAssetsOrFundBalancesBOYAmt",
            "990EZ": "IRS990EZ/NetAssetsOrFundBalancesGrp/BOYAmt",
            "990PF": f"{PF_BAL}/TotNetAstOrFundBalancesBOYAmt",
        },
    ),
    Column(
        "net_assets_eoy",
        "amount",
        {
            "990": "IRS990/NetAssetsOrFundBalancesEOYAmt",
            "990EZ": "IRS990EZ/NetAssetsOrFundBalancesGrp/EOYAmt",
            "990PF": f"{PF_BAL}/TotNetAstOrFundBalancesEOYAmt",
        },
    ),
    Column("fmv_assets_eoy", "amount", {"990PF": "IRS990PF/FMVAssetsEOYAmt"}),
    Column(
        "qualifying_distributions",
        "amount",
        {"990PF": "IRS990PF/PFQualifyingDistributionsGrp/QualifyingDistributionsAmt"},
    ),
    Column(
        "gross_receipts", "amount", {"990": "IRS990/GrossReceiptsAmt", "990EZ": "IRS990EZ/GrossReceiptsAmt"}
    ),
    Column("employee_count", "int", {"990": "IRS990/TotalEmployeeCnt"}),
    Column("volunteer_count", "int", {"990": "IRS990/TotalVolunteersCnt"}),
    Column("mission", "text", {"990": "IRS990/MissionDesc", "990EZ": "IRS990EZ/PrimaryExemptPurposeTxt"}),
    Column("py_total_revenue", "amount", {"990": "IRS990/PYTotalRevenueAmt"}),
    Column("py_total_expenses", "amount", {"990": "IRS990/PYTotalExpensesAmt"}),
    Column("py_revenue_less_expenses", "amount", {"990": "IRS990/PYRevenuesLessExpensesAmt"}),
    Column("py_contributions", "amount", {"990": "IRS990/PYContributionsGrantsAmt"}),
    Column("py_program_service_revenue", "amount", {"990": "IRS990/PYProgramServiceRevenueAmt"}),
    Column("py_investment_income", "amount", {"990": "IRS990/PYInvestmentIncomeAmt"}),
    Column("py_other_revenue", "amount", {"990": "IRS990/PYOtherRevenueAmt"}),
    Column("py_grants_paid", "amount", {"990": "IRS990/PYGrantsAndSimilarPaidAmt"}),
    Column("py_benefits_paid_to_members", "amount", {"990": "IRS990/PYBenefitsPaidToMembersAmt"}),
    Column("py_salaries_benefits", "amount", {"990": "IRS990/PYSalariesCompEmpBnftPaidAmt"}),
    Column("py_fundraising_expense", "amount", {"990": "IRS990/PYTotalProfFndrsngExpnsAmt"}),
    Column("py_other_expenses", "amount", {"990": "IRS990/PYOtherExpensesAmt"}),
]


def on_990(kind: str, pairs: list[tuple[str, str]], base: str = "IRS990") -> list[Column]:
    return [Column(name, kind, {"990": f"{base}/{tag}"}) for name, tag in pairs]


GOVERNANCE_COLUMNS = on_990(
    "int",
    [
        ("board_voting_members", "GoverningBodyVotingMembersCnt"),
        ("board_independent_members", "IndependentVotingMemberCnt"),
    ],
) + on_990(
    "bool",
    [
        ("family_or_business_relationship", "FamilyOrBusinessRlnInd"),
        ("delegated_management", "DelegationOfMgmtDutiesInd"),
        ("changed_governing_documents", "ChangeToOrgDocumentsInd"),
        ("material_diversion_of_assets", "MaterialDiversionOrMisuseInd"),
        ("has_members_or_stockholders", "MembersOrStockholdersInd"),
        ("members_elect_board", "ElectionOfBoardMembersInd"),
        ("decisions_need_member_approval", "DecisionsSubjectToApprovaInd"),
        ("minutes_of_board", "MinutesOfGoverningBodyInd"),
        ("minutes_of_committees", "MinutesOfCommitteesInd"),
        ("has_local_chapters", "LocalChaptersInd"),
        ("form_990_given_to_board", "Form990ProvidedToGvrnBodyInd"),
        ("conflict_of_interest_policy", "ConflictOfInterestPolicyInd"),
        ("conflicts_disclosed_annually", "AnnualDisclosureCoveredPrsnInd"),
        ("conflicts_monitored", "RegularMonitoringEnfrcInd"),
        ("whistleblower_policy", "WhistleblowerPolicyInd"),
        ("document_retention_policy", "DocumentRetentionPolicyInd"),
        ("ceo_pay_process", "CompensationProcessCEOInd"),
        ("other_officer_pay_process", "CompensationProcessOtherInd"),
        ("joint_venture_investment", "InvestmentInJointVentureInd"),
        ("docs_on_own_website", "OwnWebsiteInd"),
        ("docs_on_other_website", "OtherWebsiteInd"),
        ("docs_upon_request", "UponRequestInd"),
        ("financials_compiled_or_reviewed", "AccountantCompileOrReviewInd"),
        ("financials_audited", "FSAuditedInd"),
        ("has_audit_committee", "AuditCommitteeInd"),
        ("federal_single_audit_required", "FederalGrantAuditRequiredInd"),
        ("federal_single_audit_performed", "FederalGrantAuditPerformedInd"),
    ],
)

ACCOUNTING_METHOD = {
    "accrual": "IRS990/MethodOfAccountingAccrualInd",
    "cash": "IRS990/MethodOfAccountingCashInd",
    "other": "IRS990/MethodOfAccountingOtherInd",
}

SCHEDULE_J_COLUMNS = on_990(
    "bool",
    [
        ("sched_j_first_class_or_charter_travel", "FirstClassOrCharterTravelInd"),
        ("sched_j_travel_for_companions", "TravelForCompanionsInd"),
        ("sched_j_tax_gross_up_payments", "IdemnificationGrossUpPmtsInd"),
        ("sched_j_discretionary_spending_account", "DiscretionarySpendingAcctInd"),
        ("sched_j_housing_allowance", "HousingAllowanceOrResidenceInd"),
        ("sched_j_payments_for_residence", "PaymentsForUseOfResidenceInd"),
        ("sched_j_club_dues", "ClubDuesOrFeesInd"),
        ("sched_j_personal_services", "PersonalServicesInd"),
        ("sched_j_written_travel_policy", "WrittenPolicyRefTAndEExpnssInd"),
        ("sched_j_substantiation_required", "SubstantiationRequiredInd"),
        ("sched_j_compensation_committee", "CompensationCommitteeInd"),
        ("sched_j_independent_consultant", "IndependentConsultantInd"),
        ("sched_j_form_990_of_other_orgs", "Form990OfOtherOrganizationsInd"),
        ("sched_j_written_employment_contract", "WrittenEmploymentContractInd"),
        ("sched_j_compensation_survey", "CompensationSurveyInd"),
        ("sched_j_board_approval", "BoardOrCommitteeApprovalInd"),
        ("sched_j_severance_payment", "SeverancePaymentInd"),
        ("sched_j_supplemental_retirement_plan", "SupplementalNonqualRtrPlanInd"),
        ("sched_j_equity_based_comp", "EquityBasedCompArrngmInd"),
        ("sched_j_comp_based_on_revenue", "CompBasedOnRevenueOfFlngOrgInd"),
        ("sched_j_comp_based_on_related_revenue", "CompBsdOnRevRelatedOrgsInd"),
        ("sched_j_comp_based_on_net_earnings", "CompBsdNetEarnsFlngOrgInd"),
        ("sched_j_comp_based_on_related_net_earnings", "CompBsdNetEarnsRltdOrgsInd"),
        ("sched_j_non_fixed_payments", "AnyNonFixedPaymentsInd"),
        ("sched_j_initial_contract_exception", "InitialContractExceptionInd"),
        ("sched_j_rebuttable_presumption", "RebuttablePresumptionProcInd"),
    ],
    base="IRS990ScheduleJ",
)

CHECKLIST_COLUMNS = on_990(
    "bool",
    [
        ("is_501c3_charity", "DescribedInSection501c3Ind"),
        ("schedule_b_required", "ScheduleBRequiredInd"),
        ("political_campaign_activity", "PoliticalCampaignActyInd"),
        ("lobbying", "LobbyingActivitiesInd"),
        ("subject_to_proxy_tax", "SubjectToProxyTaxInd"),
        ("donor_advised_funds", "DonorAdvisedFundInd"),
        ("conservation_easements", "ConservationEasementsInd"),
        ("art_collections", "CollectionsOfArtInd"),
        ("credit_counseling", "CreditCounselingInd"),
        ("endowments", "DonorRstrOrQuasiEndowmentsInd"),
        ("reports_land_buildings", "ReportLandBuildingEquipmentInd"),
        ("reports_other_securities", "ReportInvestmentsOtherSecInd"),
        ("reports_program_investments", "ReportProgramRelatedInvstInd"),
        ("reports_other_assets", "ReportOtherAssetsInd"),
        ("reports_other_liabilities", "ReportOtherLiabilitiesInd"),
        ("fin48_footnote", "IncludeFIN48FootnoteInd"),
        ("independent_audit", "IndependentAuditFinclStmtInd"),
        ("consolidated_audit", "ConsolidatedAuditFinclStmtInd"),
        ("operates_school", "SchoolOperatingInd"),
        ("foreign_office", "ForeignOfficeInd"),
        ("foreign_activities", "ForeignActivitiesInd"),
        ("foreign_grants_to_orgs", "MoreThan5000KToOrgInd"),
        ("foreign_grants_to_individuals", "MoreThan5000KToIndividualsInd"),
        ("professional_fundraising", "ProfessionalFundraisingInd"),
        ("fundraising_events", "FundraisingActivitiesInd"),
        ("gaming", "GamingActivitiesInd"),
        ("operates_hospital", "OperateHospitalInd"),
        ("grants_to_orgs", "GrantsToOrganizationsInd"),
        ("grants_to_individuals", "GrantsToIndividualsInd"),
        ("schedule_j_required", "ScheduleJRequiredInd"),
        ("tax_exempt_bonds", "TaxExemptBondsInd"),
        ("excess_benefit_transaction", "EngagedInExcessBenefitTransInd"),
        ("excess_benefit_transaction_prior_year", "PYExcessBenefitTransInd"),
        ("loan_to_insider", "LoanOutstandingInd"),
        ("grant_to_related_person", "GrantToRelatedPersonInd"),
        ("business_with_member", "BusinessRlnWithOrgMemInd"),
        ("business_with_family_member", "BusinessRlnWithFamMemInd"),
        ("business_with_35pct_entity", "BusinessRlnWith35CtrlEntInd"),
        ("noncash_contributions", "DeductibleNonCashContriInd"),
        ("art_contributions", "DeductibleArtContributionInd"),
        ("terminated", "TerminateOperationsInd"),
        ("partial_liquidation", "PartialLiquidationInd"),
        ("disregarded_entity", "DisregardedEntityInd"),
        ("related_entity", "RelatedEntityInd"),
        ("controlled_entity", "RelatedOrganizationCtrlEntInd"),
        ("transaction_with_controlled_entity", "TransactionWithControlEntInd"),
        ("transfer_to_non_charity", "TrnsfrExmptNonChrtblRltdOrgInd"),
        ("partnership_activities", "ActivitiesConductedPrtshpInd"),
        ("schedule_o_required", "ScheduleORequiredInd"),
    ],
)

EXPENSE_LINES = [
    ("grants_domestic_orgs", "GrantsToDomesticOrgsGrp"),
    ("grants_domestic_individuals", "GrantsToDomesticIndividualsGrp"),
    ("foreign_grants", "ForeignGrantsGrp"),
    ("benefits_to_members", "BenefitsToMembersGrp"),
    ("officer_comp", "CompCurrentOfcrDirectorsGrp"),
    ("disqualified_persons_comp", "CompDisqualPersonsGrp"),
    ("other_salaries", "OtherSalariesAndWagesGrp"),
    ("pension_contributions", "PensionPlanContributionsGrp"),
    ("other_employee_benefits", "OtherEmployeeBenefitsGrp"),
    ("payroll_taxes", "PayrollTaxesGrp"),
    ("fees_management", "FeesForServicesManagementGrp"),
    ("fees_legal", "FeesForServicesLegalGrp"),
    ("fees_accounting", "FeesForServicesAccountingGrp"),
    ("fees_lobbying", "FeesForServicesLobbyingGrp"),
    ("fees_professional_fundraising", "FeesForServicesProfFundraising"),
    ("fees_investment_management", "FeesForSrvcInvstMgmntFeesGrp"),
    ("fees_other", "FeesForServicesOtherGrp"),
    ("advertising", "AdvertisingGrp"),
    ("office", "OfficeExpensesGrp"),
    ("information_technology", "InformationTechnologyGrp"),
    ("royalties", "RoyaltiesGrp"),
    ("occupancy", "OccupancyGrp"),
    ("travel", "TravelGrp"),
    ("travel_public_officials", "PymtTravelEntrtnmntPubOfclGrp"),
    ("conferences", "ConferencesMeetingsGrp"),
    ("interest", "InterestGrp"),
    ("payments_to_affiliates", "PaymentsToAffiliatesGrp"),
    ("depreciation", "DepreciationDepletionGrp"),
    ("insurance", "InsuranceGrp"),
    ("all_other", "AllOtherExpensesGrp"),
    ("joint_costs", "TotalJointCostsGrp"),
]

EXPENSE_SPLITS = [
    ("total", "TotalAmt"),
    ("program", "ProgramServicesAmt"),
    ("management", "ManagementAndGeneralAmt"),
    ("fundraising", "FundraisingAmt"),
]

GREYED_OUT_SPLITS = {
    "grants_domestic_orgs": {"management", "fundraising"},
    "grants_domestic_individuals": {"management", "fundraising"},
    "foreign_grants": {"management", "fundraising"},
    "benefits_to_members": {"management", "fundraising"},
    "fees_professional_fundraising": {"program", "management"},
}

EXPENSE_COLUMNS = [
    Column(f"exp_{line}_{split}", "amount", {"990": f"IRS990/{group}/{tag}"})
    for line, group in EXPENSE_LINES
    for split, tag in EXPENSE_SPLITS
    if split not in GREYED_OUT_SPLITS.get(line, set())
]

ENDOWMENT_COLUMNS = on_990(
    "amount",
    [
        ("endowment_balance_boy", "BeginningYearBalanceAmt"),
        ("endowment_contributions", "ContributionsAmt"),
        ("endowment_investment_earnings", "InvestmentEarningsOrLossesAmt"),
        ("endowment_grants_or_scholarships", "GrantsOrScholarshipsAmt"),
        ("endowment_other_expenditures", "OtherExpendituresAmt"),
        ("endowment_administrative_expenses", "AdministrativeExpensesAmt"),
        ("endowment_balance_eoy", "EndYearBalanceAmt"),
    ],
    base="IRS990ScheduleD/CYEndwmtFundGrp",
)

UBI_COLUMNS = [
    Column(name, kind, {"990T": f"IRS990T/{tag}"})
    for name, kind, tag in [
        ("ubi_total_ubti", "amount", "TotalUBTIAmt"),
        ("ubi_total_deductions", "amount", "TotalDeductionAmt"),
        ("ubi_total_tax", "amount", "TotalTaxAmt"),
        ("ubi_book_value_assets_eoy", "amount", "BookValueAssetsEOYAmt"),
        ("ubi_organization_501c_type", "text", "Organization501IndicatorGrp/Organization501cTypeTxt"),
        ("ubi_trade_or_business_count", "int", "Form990TScheduleAAttachedCnt"),
    ]
]

CHARITY_TYPES = {
    "ChurchInd": "church",
    "SchoolInd": "school",
    "HospitalInd": "hospital",
    "MedicalResearchOrganizationInd": "medical_research",
    "CollegeOrganizationInd": "college_support",
    "GovernmentalUnitInd": "governmental_unit",
    "PublicOrganization170Ind": "publicly_supported_170",
    "CommunityTrustInd": "community_trust",
    "AgriculturalResearchOrgInd": "agricultural_research",
    "PubliclySupportedOrg509a2Ind": "publicly_supported_509a2",
    "TestPublicSafetyInd": "public_safety_testing",
    "SupportingOrganization509a3Ind": "supporting_organization",
}

FILING_COLUMNS = (
    HEADER_COLUMNS
    + FORM_COLUMNS
    + MONEY_COLUMNS
    + GOVERNANCE_COLUMNS
    + SCHEDULE_J_COLUMNS
    + CHECKLIST_COLUMNS
    + EXPENSE_COLUMNS
    + ENDOWMENT_COLUMNS
    + UBI_COLUMNS
)

DERIVED_FILING_COLUMNS = [
    "object_id",
    "return_version",
    "period_days",
    "is_short_period",
    "is_amended",
    "is_current",
    "charity_type",
    "document_count",
    "documents",
    "source_file",
    "batch_id",
    "has_quality_issue",
    "name_normalized",
    "zip5",
    "zip4",
    "website",
    "accounting_method",
    "liabilities_derived",
]

PERSON_COLUMNS = [
    "object_id",
    "source",
    "seq",
    "name",
    "is_institution",
    "title",
    "avg_hours_per_week",
    "is_officer",
    "is_trustee_or_director",
    "is_key_employee",
    "is_highest_compensated",
    "is_former",
    "is_institutional_trustee",
    "comp_from_org",
    "comp_from_related_orgs",
    "other_comp",
    "expense_allowance",
    "services",
    "city",
    "state",
    "province",
    "zip5",
    "zip4",
    "foreign_postal_code",
    "country",
    "sj_name",
    "sj_title",
    "sj_base_comp",
    "sj_bonus",
    "sj_other_comp",
    "sj_deferred_comp",
    "sj_nontaxable_benefits",
    "sj_total_comp",
    "sj_comp_reported_on_prior_990",
    "sj_base_comp_from_related_orgs",
    "sj_bonus_from_related_orgs",
    "sj_other_comp_from_related_orgs",
    "sj_deferred_comp_from_related_orgs",
    "sj_nontaxable_benefits_from_related_orgs",
    "sj_total_comp_from_related_orgs",
    "sj_comp_reported_on_prior_990_from_related_orgs",
]

GRANT_COLUMNS = [
    "object_id",
    "source",
    "seq",
    "recipient_name",
    "recipient_ein",
    "recipient_city",
    "recipient_state",
    "recipient_province",
    "recipient_zip5",
    "recipient_zip4",
    "recipient_foreign_postal_code",
    "recipient_country",
    "recipient_irc_section_raw",
    "cash_amount",
    "non_cash_amount",
    "purpose",
    "is_placeholder_recipient",
    "assistance_type",
    "recipient_count",
    "non_cash_description",
    "valuation_method",
]

RELATED_COLUMNS = [
    "object_id",
    "source",
    "seq",
    "name",
    "related_ein",
    "primary_activity",
    "legal_domicile_state",
    "legal_domicile_country",
    "exempt_code_section_raw",
    "is_controlled",
]

LINE_COLUMNS = [
    "object_id",
    "kind",
    "seq",
    "description",
    "code",
    "amount",
    "program",
    "management",
    "fundraising",
    "is_all_other",
    "related_or_exempt",
    "unrelated_business",
    "excluded",
    "grants",
    "revenue",
    "expenses",
    "net_income",
    "deductions",
    "taxable_income",
]

PART_VII_FLAGS = {
    "is_officer": "OfficerInd",
    "is_trustee_or_director": "IndividualTrusteeOrDirectorInd",
    "is_key_employee": "KeyEmployeeInd",
    "is_highest_compensated": "HighestCompensatedEmployeeInd",
    "is_former": "FormerOfcrDirectorTrusteeInd",
    "is_institutional_trustee": "InstitutionalTrusteeInd",
}

SCHEDULE_J_AMOUNTS = {
    "sj_base_comp": "BaseCompensationFilingOrgAmt",
    "sj_bonus": "BonusFilingOrganizationAmount",
    "sj_other_comp": "OtherCompensationFilingOrgAmt",
    "sj_deferred_comp": "DeferredCompensationFlngOrgAmt",
    "sj_nontaxable_benefits": "NontaxableBenefitsFilingOrgAmt",
    "sj_total_comp": "TotalCompensationFilingOrgAmt",
    "sj_comp_reported_on_prior_990": "CompReportPrior990FilingOrgAmt",
    "sj_base_comp_from_related_orgs": "CompensationBasedOnRltdOrgsAmt",
    "sj_bonus_from_related_orgs": "BonusRelatedOrganizationsAmt",
    "sj_other_comp_from_related_orgs": "OtherCompensationRltdOrgsAmt",
    "sj_deferred_comp_from_related_orgs": "DeferredCompRltdOrgsAmt",
    "sj_nontaxable_benefits_from_related_orgs": "NontaxableBenefitsRltdOrgsAmt",
    "sj_total_comp_from_related_orgs": "TotalCompensationRltdOrgsAmt",
    "sj_comp_reported_on_prior_990_from_related_orgs": "CompReportPrior990RltdOrgsAmt",
}

RELATED_GROUPS = [
    ("tax_exempt", "IdRelatedTaxExemptOrgGrp", "DisregardedEntityName/BusinessNameLine1Txt"),
    ("partnership", "IdRelatedOrgTxblPartnershipGrp", "RelatedOrganizationName/BusinessNameLine1Txt"),
    ("corp_trust", "IdRelatedOrgTxblCorpTrGrp", "RelatedOrganizationName/BusinessNameLine1Txt"),
    ("disregarded", "IdDisregardedEntitiesGrp", "DisregardedEntityName/BusinessNameLine1Txt"),
]

LEFTOUT_COLUMNS = ["object_id", "document_name", "seq", "content"]
