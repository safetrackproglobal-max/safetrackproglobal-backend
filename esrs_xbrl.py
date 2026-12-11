"""ESRS Inline XBRL (iXBRL) export for SafeTrackPro (2026-12-12).

Tags the ESG figures SafeTrackPro measures with the EXACT concept names of the EFRAG ESRS XBRL taxonomy:
  - set1_2024:          ESRS Set 1 XBRL Taxonomy (EFRAG, final, 30 Aug 2024), namespace .../esrs/2023-12-22
  - revised_2026_draft: Revised ESRS Draft XBRL Taxonomy (EFRAG consultation, Sep 2026), namespace .../esrs/2026-08-30
Concept names, item types and period types were read from the downloaded taxonomy packages, not typed from memory.
The output is one XHTML document with hidden ix:header (schemaRef, contexts, units) and the tagged figures in tables.
It is a tagged sustainability statement for the company's filing agent / auditor, not a complete ESEF filing: a filing also
needs the full management report, the narrative ESRS disclosures and a report package.
"""
import re
from html import escape as _e

TAXONOMIES = {
    'set1_2024': {'name': 'ESRS Set 1 XBRL Taxonomy (EFRAG, 30 August 2024)', 'status': 'final',
                  'entry': 'https://xbrl.efrag.org/taxonomy/esrs/2023-12-22/esrs_all.xsd', 'ns': 'https://xbrl.efrag.org/taxonomy/esrs/2023-12-22'},
    'revised_2026_draft': {'name': 'Revised ESRS Draft XBRL Taxonomy (EFRAG consultation, September 2026)', 'status': 'draft',
                           'entry': 'https://xbrl.efrag.org/taxonomy/esrs/2026-08-30/esrs.xsd', 'ns': 'https://xbrl.efrag.org/taxonomy/esrs/2026-08-30'},
}
UTR = 'http://www.xbrl.org/2009/utr'
UNITS = {'ghg': ('tCO2e', 'utr:tCO2e'), 'energy': ('MWh', 'utr:MWh'), 'volume': ('m3', 'utr:m3'), 'mass': ('t', 'utr:t'), 'pure': ('pure', 'xbrli:pure')}

# (SafeTrackPro figure, ESRS disclosure, kind, decimals, {taxonomy: (concept local name, period type)})
# kind: ghg | energy | volume | mass | int | dec | pct (figure in %, tagged as a ratio with scale -2)
MAP = [
    ('Direct (Scope 1) GHG emissions', 'E1-6', 'ghg', 3, {
        'set1_2024': ('GrossScope1GreenhouseGasEmissions', 'duration'),
        'revised_2026_draft': ('AbsoluteGrossScope1GhgEmissionsGeneratedDuringTheReportingPeriod', 'duration')}),
    ('Energy indirect (Scope 2) GHG emissions', 'E1-6 (location-based)', 'ghg', 3, {
        'set1_2024': ('GrossLocationBasedScope2GreenhouseGasEmissions', 'duration'),
        'revised_2026_draft': ('AbsoluteGrossLocationBasedScope2GhgEmissionsGeneratedDuringTheReportingPeriod', 'duration')}),
    ('Other indirect (Scope 3) GHG emissions', 'E1-6', 'ghg', 3, {
        'set1_2024': ('GrossScope3GreenhouseGasEmissions', 'duration'),
        'revised_2026_draft': ('AbsoluteSignificantGrossScope3GhgEmissionsGeneratedDuringTheReportingPeriod', 'duration')}),
    ('Total energy consumed', 'E1-5', 'energy', 3, {
        'set1_2024': ('EnergyConsumptionRelatedToOwnOperations', 'duration'),
        'revised_2026_draft': ('TotalEnergyConsumptionRelatedToTheUndertakingSOwnOperations', 'duration')}),
    ('Renewable energy consumed', 'E1-5', 'energy', 3, {
        'set1_2024': ('EnergyConsumptionFromRenewableSources', 'duration'),
        'revised_2026_draft': ('TotalEnergyConsumptionFromRenewableSources', 'duration')}),
    ('Energy from fossil sources', 'E1-5', 'energy', 3, {
        'set1_2024': ('EnergyConsumptionFromFossilSources', 'duration'),
        'revised_2026_draft': ('TotalEnergyConsumptionFromFossilSources', 'duration')}),
    ('Renewable share of energy', 'E1-5', 'pct', 4, {
        'set1_2024': ('PercentageOfRenewableSourcesInTotalEnergyConsumption', 'duration')}),
    ('Water withdrawal', 'E3-4', 'volume', 3, {
        'set1_2024': ('WaterWithdrawals', 'duration'),
        'revised_2026_draft': ('TotalWaterWithdrawals', 'duration')}),
    ('Water consumption', 'E3-4', 'volume', 3, {
        'set1_2024': ('WaterConsumption', 'duration'),
        'revised_2026_draft': ('TotalWaterConsumption', 'duration')}),
    ('Hazardous waste generated', 'E5-5', 'mass', 3, {
        'set1_2024': ('HazardousWaste', 'duration')}),
    ('Total waste generated', 'E5-5', 'mass', 3, {
        'set1_2024': ('WasteGenerated', 'duration')}),
    ('Waste diverted from disposal (reuse, recycling)', 'E5-5', 'mass', 3, {
        'set1_2024': ('WasteGeneratedDivertedFromDisposal', 'duration')}),
    ('Fatalities as a result of work-related injury', 'S1-14', 'int', 0, {
        'set1_2024': ('NumberOfFatalitiesInOwnWorkforceAsResultOfWorkrelatedInjuries', 'duration'),
        'revised_2026_draft': ('NumberOfFatalitiesFromWorkRelatedAccidentsSubjectToLegalRestrictions', 'duration')}),
    ('Fatalities of other workers on your sites (contractors)', 'S1-14', 'int', 0, {
        'set1_2024': ('NumberOfFatalitiesAsResultOfWorkrelatedInjuriesOfOtherWorkersWorkingOnUndertakingsSites', 'duration')}),
    ('Recordable work-related ill health cases', 'S1-14', 'int', 0, {
        'set1_2024': ('NumberOfCasesOfRecordableWorkrelatedIllHealth', 'duration'),
        'revised_2026_draft': ('NumberOfCasesOfRecordableWorkRelatedIllHealthOfUndertakingSEmployeesSubjectToLegalRestrictions', 'duration')}),
    ('Share of own workforce covered by the health and safety management system', 'S1-14', 'pct', 4, {
        'set1_2024': ('PercentageOfPeopleInOwnWorkforceWhoAreCoveredByHealthAndSafetyManagementSystemBasedOnLegalRequirementsAndOrRecognisedStandardsOrGuidelines', 'duration')}),
    ('Recordable work-related injuries', 'S1-14', 'int', 0, {
        'set1_2024': ('NumberOfRecordableWorkrelatedAccidents', 'duration'),
        'revised_2026_draft': ('NumberOfRecordableWorkRelatedAccidentsAmongOwnWorkforce', 'duration')}),
    ('Days lost to work-related injuries', 'S1-14', 'int', 0, {
        'set1_2024': ('NumberOfDaysLostToWorkrelatedInjuriesAndFatalitiesFromWorkrelatedAccidentsWorkrelatedIllHealthAndFatalitiesFromIllHealth', 'duration'),
        'revised_2026_draft': ('NumberOfDaysLostToRecordableWorkRelatedAccidentsAndRecordableWorkRelatedIllHealthForUndertakingSEmployees', 'duration')}),
    ('Employees (headcount, end of year)', 'S1-6', 'int', 0, {
        'set1_2024': ('NumberOfEmployeesHeadcountAtEndOfPeriod', 'instant'),
        'revised_2026_draft': ('TotalNumberOfEmployeesHeadCountAtTheEndOfThePeriod', 'duration')}),
    ('Workers who are not employees (end of year)', 'S1-7', 'int', 0, {
        'set1_2024': ('NumberOfNonemployeesInOwnWorkforceAtEndOfPeriod', 'instant')}),
    ('Average training hours per employee', 'S1-13', 'dec', 1, {
        'set1_2024': ('AverageNumberOfTrainingHoursPerEmployeeAndOrNonemployee', 'duration'),
        'revised_2026_draft': ('AverageNumberOfTrainingHoursPerEmployee', 'duration')}),
    ('Worker concerns raised through Workplace Voice', 'S1-17', 'int', 0, {
        'set1_2024': ('NumberOfComplaintsFiledThroughChannelsForPeopleInOwnWorkforceToRaiseConcerns', 'duration')}),
    ('Confirmed incidents of corruption', 'G1-4', 'int', 0, {
        'set1_2024': ('NumberOfConfirmedIncidentsOfCorruptionOrBribery', 'duration')}),
]
# Shown, deliberately not tagged, with the reason.
NOT_TAGGED = {
    'Recordable injury rate': 'The taxonomy types this rate as a percentage; ESRS S1-14 defines it per 1,000,000 hours. Reported in the text, not tagged, '
                              'until EFRAG guidance on the unit is confirmed.',
    'Hazardous waste collected for disposal': 'Recorded in mixed units (litres, kg, drums). Enter the hazardous waste total in tonnes in ESG data to tag it.',
}


def lei_ok(lei):
    """ISO 17442 LEI: 20 characters, ISO 7064 MOD 97-10 check digits."""
    s = (lei or '').strip().upper()
    if not re.fullmatch(r'[A-Z0-9]{18}[0-9]{2}', s):
        return False
    return int(''.join(str(int(c, 36)) for c in s)) % 97 == 1


def _num(v, decimals):
    v = round(float(v), decimals)
    return f'{v:,.{decimals}f}' if decimals > 0 else f'{int(round(v)):,}'


def build(company_name, lei, year, figures, taxonomy='set1_2024', stamp='', company_ref=None):
    """figures: {SafeTrackPro figure label: value or None}. Returns (xhtml str, tagged rows, untagged rows)."""
    tx = TAXONOMIES[taxonomy]
    ok_lei = lei_ok(lei)
    scheme, ident = (('http://standards.iso.org/iso/17442', lei.strip().upper()) if ok_lei
                     else ('https://safetrackproglobal.com/company', f'company-{company_ref or "x"}'))
    tagged, untagged, units_used, ctx_used = [], [], set(), set()
    for label, dr, kind, dec, cmap in MAP:
        v = figures.get(label)
        if taxonomy not in cmap:
            untagged.append({'figure': label, 'esrs': dr, 'value': v, 'reason': 'No matching element in this taxonomy version.'})
            continue
        if v is None or not isinstance(v, (int, float)):
            untagged.append({'figure': label, 'esrs': dr, 'value': None, 'reason': 'Not measured.'})
            continue
        concept, ptype = cmap[taxonomy]
        unit = 'pure' if kind in ('int', 'dec', 'pct') else kind
        units_used.add(unit)
        ctx = 'I' if ptype == 'instant' else 'D'
        ctx_used.add(ctx)
        tagged.append({'figure': label, 'esrs': dr, 'concept': f'esrs:{concept}', 'value': v, 'kind': kind, 'decimals': dec, 'unit': unit, 'context': ctx})
    for label, why in NOT_TAGGED.items():
        if label in figures:
            untagged.append({'figure': label, 'esrs': 'S1-14' if 'injury' in label else 'E5-5', 'value': figures.get(label), 'reason': why})

    def fact(t):
        if t['kind'] == 'pct':
            return (f'<ix:nonFraction name="{t["concept"]}" contextRef="{t["context"]}" unitRef="{t["unit"]}" decimals="{t["decimals"]}" scale="-2" '
                    f'format="ixt:num-dot-decimal">{_num(t["value"], 2)}</ix:nonFraction>')
        fmt = 'ixt:num-dot-decimal' if t['decimals'] > 0 else 'ixt:num-dot-decimal'
        return (f'<ix:nonFraction name="{t["concept"]}" contextRef="{t["context"]}" unitRef="{t["unit"]}" decimals="{t["decimals"]}" '
                f'format="{fmt}">{_num(t["value"], t["decimals"])}</ix:nonFraction>')
    entity = f'<xbrli:entity><xbrli:identifier scheme="{scheme}">{_e(ident)}</xbrli:identifier></xbrli:entity>'
    ctx_xml = ''
    if 'D' in ctx_used:
        ctx_xml += f'<xbrli:context id="D">{entity}<xbrli:period><xbrli:startDate>{year}-01-01</xbrli:startDate><xbrli:endDate>{year}-12-31</xbrli:endDate></xbrli:period></xbrli:context>'
    if 'I' in ctx_used:
        ctx_xml += f'<xbrli:context id="I">{entity}<xbrli:period><xbrli:instant>{year}-12-31</xbrli:instant></xbrli:period></xbrli:context>'
    unit_xml = ''.join(f'<xbrli:unit id="{u}"><xbrli:measure>{UNITS[u][1]}</xbrli:measure></xbrli:unit>' for u in sorted(units_used))
    unit_label = {'ghg': 't CO2e', 'energy': 'MWh', 'volume': 'm³', 'mass': 't', 'pure': ''}
    rows = ''.join(f'<tr><td>{_e(t["esrs"])}</td><td>{_e(t["figure"])}</td><td class="n">{fact(t)}{" %" if t["kind"] == "pct" else ""} '
                   f'{_e(unit_label[t["unit"]])}</td><td class="c">{_e(t["concept"])}</td></tr>' for t in tagged)
    urows = ''.join(f'<tr><td>{_e(u["esrs"])}</td><td>{_e(u["figure"])}</td><td class="n">{_e(str(u["value"])) if u["value"] is not None else "not measured"}</td>'
                    f'<td class="c">{_e(u["reason"])}</td></tr>' for u in untagged)
    hidden = (f'<div style="display:none"><ix:header><ix:references><link:schemaRef xlink:type="simple" xlink:href="{tx["entry"]}"/></ix:references>'
              f'<ix:resources>{ctx_xml}{unit_xml}</ix:resources></ix:header></div>') if tagged else ''
    warn = '' if ok_lei else ('<p class="w">No valid LEI entered: the entity is identified by a SafeTrackPro reference. Add the company LEI in ESG settings '
                              'before giving this file to a filing agent.</p>')
    draft = '<p class="w">This taxonomy version is an EFRAG draft (consultation). Use Set 1 2024 for filings until the revised taxonomy is final.</p>' \
        if tx['status'] == 'draft' else ''
    html = f'''<?xml version="1.0" encoding="UTF-8"?>
<html xmlns="http://www.w3.org/1999/xhtml" xmlns:ix="http://www.xbrl.org/2013/inlineXBRL" xmlns:ixt="http://www.xbrl.org/inlineXBRL/transformation/2020-02-12"
 xmlns:xbrli="http://www.xbrl.org/2003/instance" xmlns:link="http://www.xbrl.org/2003/linkbase" xmlns:xlink="http://www.w3.org/1999/xlink"
 xmlns:iso4217="http://www.xbrl.org/2003/iso4217" xmlns:utr="{UTR}" xmlns:esrs="{tx["ns"]}" xml:lang="en">
<head><meta http-equiv="Content-Type" content="text/html; charset=UTF-8"/><title>{_e(company_name or "")} ESRS sustainability statement {year} (tagged figures)</title>
<style type="text/css">body{{font-family:Arial,sans-serif;color:#17324d;margin:24px}}table{{border-collapse:collapse;width:100%;font-size:12px}}td,th{{border-bottom:1px solid #ddd;padding:5px;text-align:left}}
.n{{white-space:nowrap;font-weight:bold}}.c{{color:#55697f;font-size:11px}}.w{{background:#fffbe6;border:1px solid #ffe58f;padding:6px;font-size:12px}}</style></head>
<body>{hidden}
<h1>{_e(company_name or "")}: ESRS sustainability statement {year}</h1>
<p>Tagged figures, {_e(tx["name"])}. {_e(stamp or "")}</p>{warn}{draft}
<h2>Tagged figures</h2><table><tr><th>ESRS</th><th>Figure</th><th>Value</th><th>XBRL element</th></tr>{rows or '<tr><td colspan="4">No figures measured yet.</td></tr>'}</table>
<h2>Figures not tagged</h2><table><tr><th>ESRS</th><th>Figure</th><th>Value</th><th>Why</th></tr>{urows}</table>
<p class="c">Prepared in SafeTrackPro from the company's own records. Element names follow the EFRAG ESRS XBRL taxonomy named above. This file tags the figures
SafeTrackPro measures; it is not a complete ESEF filing (that also needs the full management report, narrative ESRS disclosures and a report package).</p>
</body></html>'''
    return html, tagged, untagged
