"""
Document generator content library (2026-12-28).

1. Permit templates in the document hub that held only a title (68 of them) are rebuilt from the permit-to-work
   catalogue in permit_templates.py (the closest standard permit type) plus hazards, precautions, PPE and supporting
   documents for that specific job.
2. Common HSE documents that were missing are added as new templates (ids start with "stp_").
3. Risk assessments that are only one hazard table get the standard sections around it (scope, people at risk,
   rating guide, further actions, review and sign-off).

Everything is a template for guidance: general good practice, to be adapted to the site and the rules that apply.
"""
import html as _h
import re
import permit_templates as PT

_e = lambda v: _h.escape(str(v if v is not None else ''))
NOTE = ('This is a template for guidance. Adapt it to your site, your equipment and the rules that apply to you, '
        'and have a competent person review it before use.')


def _hz(hazard, consequence, likelihood, severity, controls):
    return PT._h_(hazard, consequence, likelihood, severity, controls)


# ------------------------------------------------------------------------------------------------ permits
# template id -> base permit type, description, extra hazards, extra precautions, extra PPE, extra documents
P = {}


def _p(tid, base, desc, hazards=(), prec=(), ppe=(), docs=()):
    P[tid] = {'base': base, 'desc': desc, 'hazards': list(hazards), 'prec': list(prec), 'ppe': list(ppe), 'docs': list(docs)}


# general
_p('general_get_permit_templates_safety_hold', 'general', 'General maintenance, repair or construction work with no hot work, energy isolation or other special hazard.')
_p('general_get_permit_templates_hot_work_general', 'hot_work', 'Welding, cutting, grinding or other work producing flame, sparks or heat.')
_p('general_get_permit_templates_confined_space_general', 'confined_space', 'Entry into a tank, vessel, pit, sump, duct or other enclosed space.')
# aviation
_p('aviation_get_permit_templates_aircraft_refueling', 'general', 'Fuelling or defuelling an aircraft on the apron or in a designated fuelling area.',
   [_hz('Fuel vapour ignition (static, hot brakes, ground equipment)', 'Fire, explosion', 2, 5, 'Bonding cable connected first, no ignition sources within the fuelling zone, hot brakes checked'),
    _hz('Fuel spill', 'Fire, environmental damage, slips', 3, 4, 'Deadman control attended, spill kit and fire extinguisher at the aircraft, stop on any leak'),
    _hz('Vehicle movements around the aircraft', 'Collision, crush injury', 2, 4, 'Marshaller, chocks in place, fuelling vehicle positioned for a clear exit')],
   ['Aircraft bonded to the fuelling vehicle before hoses are connected', 'Fuelling zone (typically 3 m around vents and couplings) kept clear of ignition sources',
    'Passenger and maintenance activity agreed with the captain or engineer', 'Fuel grade and quantity confirmed against the fuel order',
    'Fire extinguishers positioned and emergency stop location known'], ['Hearing protection', 'Fuel-resistant gloves'], ['Fuel order / delivery note', 'Fuel quality check record'])
_p('aviation_get_permit_templates_apu_operation', 'general', 'Starting and running an aircraft auxiliary power unit for maintenance or ground checks.',
   [_hz('APU exhaust heat and blast', 'Burns, damage to equipment', 3, 3, 'Exhaust area cordoned, no equipment or people behind the exhaust'),
    _hz('Noise', 'Hearing damage', 4, 2, 'Hearing protection, limit time near the APU'), _hz('APU fire', 'Fire, aircraft damage', 1, 5, 'Fire cover at the aircraft, APU fire test before start')],
   ['Aircraft chocked and brakes set', 'Exhaust and intake areas clear and cordoned', 'Fire extinguisher at the aircraft', 'Authorised engineer in the cockpit throughout',
    'Communication between cockpit and ground agreed'], ['Hearing protection'], ['Aircraft maintenance manual task reference'])
_p('aviation_get_permit_templates_cargo_loading_aviation', 'lifting', 'Loading and unloading cargo, baggage or ULDs with loaders and belt loaders.',
   [_hz('Struck by moving loaders or vehicles', 'Crush injury', 3, 4, 'Banksman, defined vehicle routes, guide-in and guide-out of equipment'),
    _hz('Dangerous goods in the load', 'Fire, toxic exposure', 2, 5, 'NOTOC checked, damaged packages not loaded, DG trained staff'),
    _hz('Manual handling of baggage', 'Back injury', 4, 2, 'Team lifts for heavy items, belt loaders, rotation of tasks')],
   ['Load sheet and loading instruction available', 'Equipment brakes, stabilisers and bumpers checked', 'Aircraft door sill protected',
    'Dangerous goods checked against the NOTOC'], ['Hearing protection'], ['Loading instruction / load sheet', 'NOTOC (dangerous goods)'])
_p('aviation_get_permit_templates_confined_space_aviation', 'confined_space', 'Entry into aircraft compartments such as wing boxes, bays or fuel-free tanks.')
_p('aviation_get_permit_templates_deicing', 'general', 'De-icing and anti-icing an aircraft with heated fluid from a de-icing vehicle.',
   [_hz('Fall from the de-icing basket or vehicle', 'Serious injury', 2, 5, 'Basket guard rails, harness where required, wind limits observed'),
    _hz('Hot fluid spray', 'Burns, eye injury', 3, 3, 'Face shield, spray only from the agreed position, nozzle checks'),
    _hz('Vehicle close to the aircraft', 'Collision damage', 3, 3, 'Clearances marked, spotter, slow approach'),
    _hz('Slippery ground from fluid', 'Slips and falls', 4, 2, 'Anti-slip footwear, glycol recovery, cones around the area')],
   ['Captain informed and engines / APU in the agreed state', 'Fluid type and mix checked against the holdover table', 'Spray areas agreed (no spraying into engines, sensors or doors)',
    'Communication method with the flight crew agreed', 'Post-treatment check of critical surfaces done and reported'],
   ['Face shield', 'Waterproof clothing', 'Anti-slip boots'], ['De-icing fluid batch record', 'Holdover time table in use'])
_p('aviation_get_permit_templates_engine_run', 'general', 'Ground running of aircraft engines for maintenance tests.',
   [_hz('Jet blast or propeller', 'Fatal injury, damage to equipment', 2, 5, 'Run-up area cordoned, danger zones briefed, observers at safe distance'),
    _hz('Engine ingestion of people or objects', 'Fatal injury, engine damage', 1, 5, 'Intake danger area kept clear, FOD check before start'),
    _hz('Noise', 'Hearing damage', 4, 3, 'Double hearing protection near the aircraft, limit exposure time')],
   ['Approved run-up position and ATC / apron control clearance', 'Aircraft chocked, tied down if required, brakes set', 'FOD inspection of the area completed',
    'Fire cover in place', 'Qualified engine run crew only', 'Communication between cockpit and ground observer agreed'],
   ['Double hearing protection'], ['Engine run authorisation of the crew', 'ATC / apron control clearance reference'])
_p('aviation_get_permit_templates_fuel_tank_entry', 'confined_space', 'Entry into an aircraft fuel tank for inspection or repair after defuelling and venting.',
   [_hz('Fuel vapour in the tank', 'Fire, explosion, intoxication', 3, 5, 'Defuel, drain and ventilate; continuous gas monitoring; intrinsically safe tools and lights')],
   ['Tank defuelled, drained and vented', 'Aircraft electrically bonded and power removed', 'Only intrinsically safe equipment used inside'],
   ['Fuel-resistant overalls and gloves'], ['Defuel record'])
_p('aviation_get_permit_templates_ground_power', 'electrical', 'Connecting and disconnecting ground power units to an aircraft.',
   [_hz('Arc or shock from the GPU cable', 'Burns, electric shock', 2, 4, 'Cable inspected, connect with the GPU off, correct voltage and frequency selected')],
   ['GPU positioned with a clear exit path and chocks', 'Cable and plug inspected', 'Connect and disconnect only with the output off', 'Aircraft engineer confirms power acceptance'])
_p('aviation_get_permit_templates_hot_work_aviation', 'hot_work', 'Hot work in a hangar or on the apron near aircraft or fuel.',
   [_hz('Aircraft fuel or hydraulic fluid nearby', 'Fire', 2, 5, 'Aircraft moved or protected, fuel systems isolated, fire blankets')],
   ['Aircraft defuelled or the work area kept clear of fuel vents', 'Hangar fire system status confirmed with the fire service'])
_p('aviation_get_permit_templates_ramp_entry', 'general', 'Access to the ramp or apron for work outside normal ground handling.',
   [_hz('Aircraft and vehicle movements', 'Fatal injury', 2, 5, 'Escort or apron-trained person, stay in marked areas, high-visibility clothing'),
    _hz('Jet blast', 'Serious injury', 2, 4, 'Keep clear of aircraft with beacons on'), _hz('Foreign object debris (FOD)', 'Engine damage', 3, 3, 'Tools and materials controlled, FOD sweep at the end')],
   ['Apron control informed of the work and its location', 'Valid airside pass for everyone', 'Vehicle with beacon and airside permit if driven',
    'Tool and material count before and after'], ['Hearing protection'], ['Airside passes', 'Airside driving permit (if driving)'])
# chemical
_p('chemical_get_permit_templates_chemical_transfer', 'line_breaking', 'Transfer of chemicals between tanks, tankers, drums or process equipment.',
   [_hz('Wrong product into the wrong tank', 'Violent reaction, release', 2, 5, 'Product and tank identity checked by two people, labelled lines'),
    _hz('Hose or coupling failure', 'Chemical splash, release', 3, 4, 'Hoses inspected and rated, couplings secured, spill containment under connections'),
    _hz('Static discharge with flammable liquids', 'Fire, explosion', 2, 5, 'Earthing and bonding, controlled flow rate')],
   ['Receiving tank has room for the full quantity (ullage checked)', 'Product checked against the SDS and the delivery note', 'Earthing and bonding connected',
    'Emergency shower and eyewash tested and nearby', 'Spill kit at the transfer point'], ['Chemical splash goggles and face shield', 'Chemical-resistant gloves and apron'],
   ['Safety data sheet', 'Transfer procedure'])
_p('chemical_get_permit_templates_confined_space_chemical', 'confined_space', 'Entry into a chemical tank, vessel, pit or bund.',
   [_hz('Chemical residues and toxic vapour', 'Poisoning, burns', 3, 5, 'Cleaning and neutralising before entry, testing for the specific substances, respiratory protection')],
   ['Previous contents and their SDS reviewed', 'Testing includes the specific toxic substances, not only O2 / LEL / H2S / CO'], docs=['Safety data sheet of previous contents'])
_p('chemical_get_permit_templates_exothermic_reaction', 'general', 'Running a process step with an exothermic reaction outside normal operation (trial, first batch, changed recipe).',
   [_hz('Runaway reaction', 'Overpressure, explosion, toxic release', 2, 5, 'Reaction hazard data reviewed, dosing rate limited, cooling and relief confirmed'),
    _hz('Loss of cooling or agitation', 'Runaway reaction', 2, 5, 'Alarms and interlocks tested, stop-dosing action agreed'),
    _hz('Toxic or flammable off-gas', 'Exposure, fire', 2, 4, 'Vent and scrubber in service, gas detection')],
   ['Reaction hazard assessment (heat of reaction, onset temperature) reviewed', 'Cooling, agitation and emergency relief checked', 'Dosing limits and stop criteria written down',
    'Operator stays at the controls during dosing', 'Emergency response plan for a runaway briefed'], docs=['Reaction hazard assessment', 'Batch instruction'])
_p('chemical_get_permit_templates_high_pressure', 'line_breaking', 'Work on or testing of systems under high pressure (hydraulic, pneumatic or process).',
   [_hz('Stored pressure released', 'Injection injury, impact from parts', 3, 5, 'Depressurise and verify zero, restrain hoses, exclusion zone during testing'),
    _hz('Pressure test failure', 'Flying fragments', 2, 5, 'Test pressure limited to the rating, prefer hydrostatic testing, barriers')],
   ['System depressurised and zero pressure verified at two points', 'Exclusion zone set for pressure testing', 'Gauges and relief valves calibrated'], docs=['Pressure test procedure'])
_p('chemical_get_permit_templates_hot_work_chemical', 'hot_work', 'Hot work in a chemical plant, store or process area.',
   [_hz('Flammable vapour from process or drains', 'Fire, explosion', 3, 5, 'Continuous gas monitoring, drains sealed, process equipment isolated and purged')],
   ['Continuous flammable gas monitoring at the work point', 'Nearby process equipment isolated or confirmed gas-free'])
_p('chemical_get_permit_templates_line_breaking', 'line_breaking', 'Opening process lines, flanges, valves or equipment that held chemicals.')
_p('chemical_get_permit_templates_maintenance_chemical', 'isolation', 'Mechanical or electrical maintenance on chemical plant equipment.',
   [_hz('Residual chemicals in equipment', 'Burns, poisoning', 3, 4, 'Drain, flush and neutralise; check before opening')],
   ['Equipment drained, flushed and confirmed free of chemicals'], ['Chemical-resistant gloves'], ['Safety data sheet'])
_p('chemical_get_permit_templates_reactor_entry', 'confined_space', 'Entry into a reactor vessel for inspection, cleaning or repair.',
   [_hz('Agitator or other moving parts', 'Crush or entanglement', 2, 5, 'Agitator locked out and verified, positive isolation of all lines'),
    _hz('Residues of reactants or catalysts', 'Poisoning, burns, fire', 3, 5, 'Cleaning, purging and testing for specific substances')],
   ['All feed, vent and utility lines positively isolated (blinds or disconnection)', 'Agitator isolated and tested for no movement'])
_p('chemical_get_permit_templates_sampling_permit', 'general', 'Taking samples from process lines, tanks or reactors.',
   [_hz('Chemical splash or release at the sample point', 'Burns, eye injury', 3, 4, 'Closed sampling systems where possible, open valve slowly, stand to the side'),
    _hz('Toxic vapour', 'Exposure', 2, 4, 'Sample in ventilated area, gas monitor for toxic substances')],
   ['Sample point, container and label ready before opening', 'Sampling done as described in the procedure', 'Sample transported in a closed, labelled secondary container'],
   ['Chemical splash goggles', 'Chemical-resistant gloves'], ['Sampling procedure', 'Safety data sheet'])
_p('chemical_get_permit_templates_tank_entry_chemical', 'confined_space', 'Entry into a chemical storage tank.',
   [_hz('Sludge or residues releasing gas when disturbed', 'Poisoning', 3, 5, 'Continuous monitoring while working, respiratory protection as assessed')])
# education
_p('education_get_permit_templates_after_hours', 'general', 'Access to school or campus buildings outside normal hours.',
   [_hz('Working alone', 'Delay in help after an accident', 3, 3, 'Sign-in and sign-out, check-in calls, lone-working arrangements'),
    _hz('Security and building alarms', 'Confrontation, false alarm', 2, 2, 'Security informed, alarm codes managed')],
   ['Security or site manager informed of the names, areas and times', 'Emergency contacts and first aid arrangements known', 'Areas locked and alarmed after leaving'], docs=['Sign-in record'])
_p('education_get_permit_templates_chemical_lab', 'general', 'Use of a chemistry laboratory, chemical store or preparation room.',
   [_hz('Hazardous chemicals', 'Burns, poisoning, fire', 3, 4, 'Risk assessment for each practical, fume cupboard use, smallest quantities'),
    _hz('Incompatible chemicals mixed', 'Violent reaction', 2, 4, 'Segregated storage, prepared solutions labelled')],
   ['Risk assessment for the activity checked', 'Fume cupboard tested and in date', 'Eyewash and first aid kit available', 'Waste containers labelled'],
   ['Laboratory coat', 'Safety goggles', 'Gloves as the risk assessment says'], ['Practical risk assessment', 'Safety data sheets'])
_p('education_get_permit_templates_contractor_access', 'general', 'Contractors working on school or campus premises.',
   [_hz('Contractors near students and staff', 'Injury to others, safeguarding issues', 3, 4, 'Work zones fenced, work timed out of school hours, supervision'),
    _hz('Asbestos in older buildings', 'Long-term illness', 2, 5, 'Asbestos register checked before any work on the fabric of the building')],
   ['Contractor signed in and briefed on fire, first aid and safeguarding', 'Asbestos register checked', 'Work area separated from students'], docs=['Contractor risk assessment and method statement', 'Asbestos register extract', 'Safeguarding check records'])
_p('education_get_permit_templates_event_permit', 'general', 'School or campus events: performances, open days, fairs and gatherings.',
   [_hz('Crowd density and blocked exits', 'Crush, delay in evacuation', 2, 5, 'Capacity limit, exits kept clear, stewards'),
    _hz('Temporary electrics and equipment', 'Fire, shock', 2, 4, 'Equipment tested, cables protected'), _hz('Lost or unaccompanied children', 'Harm to a child', 2, 5, 'Supervision ratios, lost-child point')],
   ['Capacity and steward numbers agreed', 'Evacuation plan briefed to stewards', 'First aid cover arranged', 'Food hygiene arrangements if food is served'], docs=['Event risk assessment', 'Steward list'])
_p('education_get_permit_templates_facility_access', 'general', 'Access to restricted areas: roofs, plant rooms, boiler rooms, kitchens, workshops.',
   [_hz('Plant and machinery', 'Entanglement, burns', 2, 4, 'Only competent people, plant isolated where needed'), _hz('Falls from roofs', 'Serious injury', 2, 5, 'Roof access only with edge protection or fall restraint')],
   ['Reason for access and area recorded', 'Key holder informed', 'Area left secure afterwards'])
_p('education_get_permit_templates_field_trip', 'general', 'Off-site educational visits and field trips.',
   [_hz('Road travel', 'Injury', 2, 4, 'Approved transport, seat belts, head counts'), _hz('Water, heights or terrain at the venue', 'Drowning, falls', 2, 5, 'Venue risk assessment, supervision ratios, no unplanned water activities'),
    _hz('Medical conditions of students', 'Medical emergency', 3, 4, 'Medical information and medicines carried, first aider on the trip')],
   ['Parent or guardian consent received', 'Supervision ratio agreed', 'Emergency contacts and school contact carried', 'Venue risk assessment received'],
   docs=['Visit risk assessment', 'Consent forms', 'Medical and emergency contact list'])
_p('education_get_permit_templates_lab_work', 'general', 'Practical work in a science or technology laboratory.',
   [_hz('Chemicals, biological materials or equipment', 'Injury, exposure', 3, 3, 'Risk assessment for the practical, demonstration first')],
   ['Practical risk assessment checked', 'Equipment checked before use', 'Students briefed on safety rules'], ['Safety goggles', 'Laboratory coat'])
_p('education_get_permit_templates_maintenance_work', 'general', 'Maintenance work by the school or campus team.',
   [_hz('Work near students', 'Injury to others', 3, 3, 'Work outside school hours or area fenced'), _hz('Asbestos disturbance', 'Long-term illness', 2, 5, 'Asbestos register checked')],
   ['Asbestos register checked', 'Area fenced and signed'])
_p('education_get_permit_templates_science_demo', 'general', 'Science demonstrations with chemicals, flames, pressure or electricity.',
   [_hz('Explosion, fire or splash during the demonstration', 'Burns, eye injury', 2, 4, 'Rehearsed beforehand, safety screen, audience at a safe distance')],
   ['Demonstration rehearsed and risk assessed', 'Safety screen and fire extinguisher in place', 'Audience distance marked'], ['Face shield', 'Laboratory coat'], ['Demonstration risk assessment'])
_p('education_get_permit_templates_sports_activity', 'general', 'Sports activities, matches and physical education outside normal lessons.',
   [_hz('Injuries during play', 'Sprains, fractures, head injury', 3, 3, 'Qualified coach, warm-up, correct equipment'), _hz('Heat or weather', 'Heat illness, lightning', 2, 4, 'Weather checked, water breaks, stop rules for lightning')],
   ['Facility and equipment inspected', 'First aid cover and emergency access', 'Weather checked'], docs=['Activity risk assessment'])
# single-industry generic permits
_p('energy_get_permit_templates_energy_permit', 'isolation', 'Work on power generation, transmission or distribution equipment.',
   [_hz('High voltage and stored energy', 'Electrocution, arc flash', 2, 5, 'Switching programme, isolation, proving dead, earthing'),
    _hz('Steam, hot water and pressure (thermal plant)', 'Burns', 2, 5, 'Isolation and drain-down, cooling time')],
   ['Switching programme approved', 'Equipment proved dead and earthed', 'Arc flash boundary and PPE category set'], ['Arc-rated clothing'], ['Switching programme', 'Sanction-for-test (if testing)'])
_p('healthcare_get_permit_templates_healthcare_permit', 'general', 'Maintenance, construction or contractor work in a hospital or clinic.',
   [_hz('Dust and contamination affecting patients', 'Hospital-acquired infection', 3, 5, 'Infection control risk assessment, dust barriers, negative pressure where needed'),
    _hz('Interruption to medical gases or power', 'Harm to patients', 2, 5, 'Clinical departments agree shutdowns, back-up supplies'), _hz('Work near patients and visitors', 'Injury to others', 3, 3, 'Areas fenced, quiet work, timing agreed')],
   ['Infection prevention team has approved the work', 'Clinical area manager agrees the timing', 'Medical gas and electrical shutdowns planned with back-up'],
   docs=['Infection control risk assessment', 'Medical gas permit (if gases are affected)'])
_p('maritime_get_permit_templates_maritime_permit', 'general', 'Work on board a vessel or at a port or terminal.',
   [_hz('Falls overboard or into holds', 'Drowning, serious injury', 2, 5, 'Lifejackets near edges, guard rails, harness'), _hz('Ship movement and weather', 'Falls, struck by loads', 3, 3, 'Weather checked, work stopped in heavy weather')],
   ['Master or chief officer authorises the work', 'Work co-ordinated with cargo and ship operations', 'Lifejackets and lifebuoys available'], ['Lifejacket'])
_p('maritime_get_risk_assessments_chemical_handling_permit', 'line_breaking', 'Handling or transferring chemicals on board or at a terminal.',
   [_hz('Chemical splash or vapour', 'Burns, poisoning', 3, 4, 'SDS read, closed transfer, PPE'), _hz('Spill to sea', 'Pollution', 2, 4, 'Scuppers plugged, spill kit, SOPEP equipment')],
   ['Scuppers plugged and drip trays in place', 'SDS and spill equipment available'], ['Chemical splash goggles', 'Chemical gloves'], ['Safety data sheet', 'SOPEP'])
_p('maritime_get_risk_assessments_confined_space_permit', 'confined_space', 'Entry into ballast tanks, cargo holds, void spaces or other enclosed spaces on board.',
   [_hz('Oxygen-deficient or toxic atmosphere in tanks and holds', 'Asphyxiation', 3, 5, 'Ventilate, test at several levels, continuous monitoring')],
   ['Enclosed space rescue drill done within the vessel\'s drill period', 'Officer of the watch informed'])
_p('maritime_get_risk_assessments_crane_permit', 'lifting', 'Use of ship or shore cranes for cargo, stores or equipment.',
   [_hz('Vessel motion during lifts', 'Swinging loads, dropped loads', 3, 4, 'Wind and swell limits, tag lines, stop rules')], ['Wind and swell limits agreed'])
_p('maritime_get_risk_assessments_electrical_permit', 'electrical', 'Electrical work on board or at a port installation.',
   [_hz('Wet and salty conditions', 'Electric shock', 3, 5, 'Isolation, RCD protection, dry working area')])
_p('maritime_get_risk_assessments_excavation_permit', 'excavation', 'Excavation at a port, quay or terminal.',
   [_hz('Water ingress near the quay', 'Collapse, flooding of the excavation', 3, 4, 'Dewatering, shoring designed for saturated ground')])
_p('maritime_get_risk_assessments_hot_work_permit', 'hot_work', 'Hot work on board a vessel or at a terminal.',
   [_hz('Fire spreading through bulkheads or decks', 'Fire in an unseen space', 3, 5, 'Fire watch on both sides of bulkheads and decks, adjacent spaces checked')],
   ['Adjacent compartments checked and a fire watch posted on the other side'])
_p('maritime_get_risk_assessments_lifting_permit', 'lifting', 'Lifting operations on board or at a quay.')
_p('maritime_get_risk_assessments_radiography_permit', 'radiography', 'Industrial radiography on board or at a terminal.')
_p('maritime_get_risk_assessments_welding_permit', 'hot_work', 'Welding on board or at a terminal.')
_p('maritime_get_risk_assessments_work_at_height_permit', 'work_at_height', 'Work aloft or over the side of a vessel.',
   [_hz('Falling overboard', 'Drowning', 2, 5, 'Harness and lifejacket, rescue boat or lifebuoy ready')], ['Vessel stopped or not moving in a way that affects the work'], ['Lifejacket'])
# manufacturing
_p('manufacturing_get_permit_templates_chemical_handling', 'general', 'Handling, decanting or mixing chemicals in a production area.',
   [_hz('Chemical splash or fumes', 'Burns, eye injury, respiratory illness', 3, 4, 'SDS read, LEV, closed transfer where possible'), _hz('Incompatible chemicals', 'Violent reaction', 2, 4, 'Segregation, labelled containers')],
   ['SDS available and read', 'Eyewash and shower checked', 'Spill kit available'], ['Chemical splash goggles', 'Chemical-resistant gloves'], ['Safety data sheet', 'Chemical risk assessment'])
_p('manufacturing_get_permit_templates_confined_space_manufacturing', 'confined_space', 'Entry into silos, hoppers, pits, ovens or vessels in a factory.',
   [_hz('Engulfment in powders or grain', 'Suffocation', 2, 5, 'Material discharged, flow isolated, never walk on bridged material')])
_p('manufacturing_get_permit_templates_electrical_manufacturing', 'electrical', 'Electrical work on production machinery and factory distribution.')
_p('manufacturing_get_permit_templates_forklift_operation', 'general', 'Forklift operation in an area or task outside normal routes, or by visiting operators.',
   [_hz('Pedestrians struck by the forklift', 'Fatal injury', 3, 5, 'Segregated routes, banksman, horn and lights'), _hz('Overturning or dropped loads', 'Crush injury', 2, 5, 'Rated capacity checked, load secured, no travel with raised loads')],
   ['Operator licence and training checked', 'Pre-use check done', 'Route and pedestrian areas agreed'], docs=['Operator training record', 'Pre-use checklist'])
_p('manufacturing_get_permit_templates_hot_work_manufacturing', 'hot_work', 'Hot work in a factory, warehouse or production area.',
   [_hz('Dust, oil or packaging nearby', 'Fire', 3, 5, 'Area cleaned of dust and combustibles, fire watch')])
_p('manufacturing_get_permit_templates_line_maintenance', 'isolation', 'Maintenance, cleaning or changeover on a production line.',
   [_hz('Line restarted while people are inside guards', 'Entanglement, amputation', 2, 5, 'Personal locks on every isolation point, try-start test')], ['Every person working on the line has their own lock on the isolation'])
_p('manufacturing_get_permit_templates_lockout_tagout', 'isolation', 'Isolation of all energy sources of a machine before work (lockout / tagout).')
_p('manufacturing_get_permit_templates_machine_maintenance', 'isolation', 'Maintenance and repair of machines.',
   [_hz('Moving parts and stored energy (springs, gravity, hydraulics)', 'Crush, entanglement', 3, 5, 'Isolate all energy, block raised parts, bleed pressure')])
_p('manufacturing_get_permit_templates_press_operation', 'isolation', 'Setting, tool changes and maintenance on power presses.',
   [_hz('Ram stroke while hands are in the tool area', 'Amputation', 2, 5, 'Isolation, safety blocks between the platens, guard and interlock check')],
   ['Safety blocks in place between the platens', 'Guards and interlocks checked before handing back'], docs=['Press guard inspection record'])
_p('manufacturing_get_permit_templates_robotic_cell', 'isolation', 'Entry into a robot cell for teaching, maintenance or clearing faults.',
   [_hz('Unexpected robot motion', 'Impact, crush', 2, 5, 'Cell isolated or robot in reduced speed teach mode with enabling device, personal lock on the gate')],
   ['Robot in a safe state (isolated, or teach mode at reduced speed with an enabling device)', 'Personal lock on the cell gate', 'Other cell equipment (conveyors, fixtures) isolated'])
# mining
_p('mining_get_permit_templates_shaft_work', 'work_at_height', 'Work in or on a mine shaft: inspection, maintenance or repair.',
   [_hz('Falling objects in the shaft', 'Fatal injury', 3, 5, 'Tools tethered, shaft closed to other traffic, overhead protection'),
    _hz('Unplanned conveyance movement', 'Crush injury', 2, 5, 'Winder isolated or under signalled control, communication with the winder driver')],
   ['Shaft closed to other traffic', 'Signalling system tested with the winder driver', 'Tools and materials tethered'], docs=['Shaft work procedure'])
_p('mining_get_permit_templates_blast_zone_entry', 'general', 'Entry into a blast area or exclusion zone before clearance or for inspection.',
   [_hz('Misfire or unexploded explosives', 'Fatal injury', 2, 5, 'Entry only after the shotfirer clears the area, wait time after the blast'), _hz('Blast fumes', 'Poisoning', 3, 4, 'Ventilation time, gas test before entry')],
   ['Shotfirer has declared the area clear', 'Wait time after the blast observed', 'Gas test for blast fumes done'], docs=['Blast clearance record'])
_p('mining_get_permit_templates_confined_space_mining', 'confined_space', 'Entry into confined spaces at a mine: bins, chutes, tanks, sumps.')
_p('mining_get_permit_templates_emergency_response_mining', 'general', 'Planned emergency response activity: rescue team deployment, drills or re-entry after an incident.',
   [_hz('Unknown conditions after an incident', 'Injury to rescuers', 3, 5, 'Rescue team trained, breathing apparatus, fresh-air base, controller on surface')],
   ['Incident controller appointed', 'Rescue team checked in and equipment tested', 'Communication with the surface agreed'], docs=['Emergency response plan'])
_p('mining_get_permit_templates_ground_control', 'general', 'Work in areas of unsupported or recently disturbed ground: scaling, support installation, inspection.',
   [_hz('Rockfall or ground collapse', 'Fatal injury', 3, 5, 'Work only under supported ground, barring down, geotechnical inspection')],
   ['Geotechnical inspection of the area done', 'Barring down done before support work', 'Nobody under unsupported ground'], ['Safety helmet with lamp'], ['Ground control management plan'])
_p('mining_get_permit_templates_high_voltage_mining', 'electrical', 'Work on high-voltage equipment at a mine: substations, trailing cables, draglines.',
   [_hz('Trailing cable damage', 'Electrocution', 2, 5, 'Cable inspected, earth leakage protection tested')], ['Switching programme approved', 'Equipment proved dead and earthed'], ['Arc-rated clothing'])
_p('mining_get_permit_templates_hot_work_mining', 'hot_work', 'Hot work at a mine, including underground.',
   [_hz('Methane or coal dust underground', 'Explosion', 2, 5, 'Methane test before and during work, stone dusting, fire watch')], ['Methane tested before and during the work (where relevant)'])
_p('mining_get_permit_templates_vehicle_entry', 'general', 'Entry of light vehicles or visitors into areas with heavy mobile equipment.',
   [_hz('Light vehicle hidden from haul trucks', 'Fatal collision', 3, 5, 'Radio contact, flags and beacons, escort, positive communication before passing')],
   ['Radio on the operating channel', 'Buggy whip / flag and beacon fitted', 'Escort by an authorised driver'], docs=['Site driving authorisation'])
_p('mining_get_permit_templates_ventilation_work', 'general', 'Changes to mine ventilation: fans, doors, stoppings or regulators.',
   [_hz('Loss of ventilation to working areas', 'Asphyxiation, gas build-up', 2, 5, 'Change planned with the ventilation officer, people withdrawn from affected areas')],
   ['Ventilation officer approves the change', 'Affected areas identified and people withdrawn', 'Gas monitoring after the change'], docs=['Ventilation change plan'])
_p('mining_get_permit_templates_water_management', 'general', 'Dewatering, pumping and work near water storage, dams or pits.',
   [_hz('Drowning near water bodies', 'Fatal injury', 2, 5, 'Lifejackets, edge protection, never work alone near water'), _hz('Pump electrics in wet areas', 'Electric shock', 2, 5, 'Earth leakage protection, isolation before handling')],
   ['Lifejackets and rescue equipment at the water edge', 'Electrical isolation of pumps before work'], ['Lifejacket'])
_p('pharmaceutical_get_permit_templates_pharmaceutical_permit', 'general', 'Maintenance or contractor work in a pharmaceutical production area or cleanroom.',
   [_hz('Exposure to potent compounds', 'Health effects', 2, 5, 'Equipment cleaned and verified, containment, respiratory protection'),
    _hz('Product contamination', 'Quality failure', 3, 4, 'Gowning, cleanroom rules, quality approval before restart')],
   ['Quality assurance agrees the work and the restart', 'Equipment cleaned and verified', 'Gowning and cleanroom procedure followed'], docs=['Change control reference'])
_p('transportation_get_permit_templates_transportation_permit', 'general', 'Work at depots, yards or along transport routes.',
   [_hz('Moving vehicles and trains', 'Fatal injury', 3, 5, 'Safe system of work, lookouts, traffic management'), _hz('Work on or near the road or track', 'Struck by traffic', 3, 5, 'Possession or traffic management in place')],
   ['Traffic management or track possession in place', 'Lookouts or barriers set'], docs=['Traffic management plan'])


def permit_html(tid, title=''):
    spec = P[tid]
    base = PT.PERMIT_TYPE_BY_KEY[spec['base']]
    ppe = list(dict.fromkeys(base['ppe'] + spec['ppe']))
    permit = {
        'permit_number': '', 'permit_type': spec['base'], 'title': title or base['name'], 'location': '', 'start_at': '', 'end_at': '',
        'risk_level': '', 'status': 'draft', 'work_description': spec['desc'],
        'data': {
            'hazards': spec['hazards'] + base['hazards'],
            'precautions': [{'text': t} for t in spec['prec'] + base['precautions']],
            'gas_tests': ([{'time': '', 'location': ''} for _ in range(3)] if base.get('gas_test') else []),
            'ppe': ppe,
            'required_documents': [{'name': d} for d in dict.fromkeys(spec['docs'] + base['required_documents'])],
            'signatories': [{'role': r} for r in base['signatories']],
            'custom_fields': [{'label': 'Number of people in the work party', 'value': ''}, {'label': 'Emergency contact / radio channel', 'value': ''}],
        },
    }
    out = PT.render_permit_html(permit)
    if title and title != base['name']:
        out = out.replace(f'<td>{_e(base["name"])}</td>', f'<td>{_e(title)} (based on the {_e(base["name"])})</td>', 1)
    return (TH_FIX + '<div class="stpd">' + out + f'<p class="note">{_e(NOTE)}</p></div>')


# the document page's own style prints table headings in white; keep ours readable
TH_FIX = '<style>.stpd th,.stpd table.grid th{color:#1f1f1f !important;background:#eef2f7 !important;font-weight:bold}</style>'

# ------------------------------------------------------------------------------------------------ generic document builder
CSS = ('<style>.stpd table{border-collapse:collapse;width:100%;margin:4px 0 10px}.stpd th,.stpd td{border:1px solid #c9d1dc;padding:5px;vertical-align:top;text-align:left}'
       '.stpd th{background:#eef2f7;color:#1f1f1f}.stpd h2{border-bottom:2px solid #1E3D58;color:#1E3D58;padding:2px 0;margin:14px 0 6px}.stpd .k{background:#f5f7fa;font-weight:bold;width:32%}'
       '.stpd .note{font-size:90%;color:#555}.stpd td.blank{height:22px}</style>')


def _rows(n, cols):
    return ''.join('<tr>' + ''.join('<td class="blank"></td>' for _ in range(cols)) + '</tr>' for _ in range(n))


def build(title, purpose, sections):
    out = [CSS, TH_FIX, '<div class="stpd">', f'<p><b>Purpose:</b> {_e(purpose)}</p>']
    for i, (head, kind, data) in enumerate(sections, 1):
        out.append(f'<h2>{i}. {_e(head)}</h2>')
        if kind == 'p':
            out.append(f'<p>{_e(data)}</p>')
        elif kind == 'list':
            out.append('<ul>' + ''.join(f'<li>{_e(x)}</li>' for x in data) + '</ul>')
        elif kind == 'fields':
            out.append('<table>' + ''.join(f'<tr><td class="k">{_e(x)}</td><td></td></tr>' for x in data) + '</table>')
        elif kind == 'table':
            heads, rows, blank = data[0], data[1], (data[2] if len(data) > 2 else 0)
            out.append('<table><tr>' + ''.join(f'<th>{_e(x)}</th>' for x in heads) + '</tr>'
                       + ''.join('<tr>' + ''.join(f'<td>{_e(c)}</td>' for c in r) + '</tr>' for r in rows) + _rows(blank, len(heads)) + '</table>')
        elif kind == 'check':
            out.append('<table><tr><th>Check</th><th>Yes</th><th>No</th><th>N/A</th><th>Comment</th></tr>'
                       + ''.join(f'<tr><td>{_e(x)}</td><td>☐</td><td>☐</td><td>☐</td><td></td></tr>' for x in data) + '</table>')
        elif kind == 'sign':
            out.append('<table><tr><th>Role</th><th>Name</th><th>Signature</th><th>Date</th></tr>'
                       + ''.join(f'<tr><td>{_e(x)}</td><td></td><td></td><td></td></tr>' for x in data) + '</table>')
        elif kind == 'matrix':
            out.append(MATRIX)
    out.append(f'<p class="note">{_e(NOTE)}</p></div>')
    return ''.join(out)


MATRIX = ('<table><tr><th>Likelihood \\ Severity</th><th>1 Minor</th><th>2 Moderate</th><th>3 Serious</th><th>4 Major</th><th>5 Catastrophic</th></tr>'
          + ''.join(f'<tr><th>{l} {n}</th>' + ''.join(f'<td>{l * s}</td>' for s in range(1, 6)) + '</tr>'
                    for l, n in ((5, 'Almost certain'), (4, 'Likely'), (3, 'Possible'), (2, 'Unlikely'), (1, 'Rare')))
          + '</table><p class="note">Risk = likelihood × severity. Low 1-4 · Medium 5-9 · High 10-16 · Extreme 17-25. '
            'High and extreme risks need further controls before work starts.</p>')
DETAILS = ('Document details', 'fields', ['Company / site', 'Area or department', 'Prepared by', 'Date', 'Reviewed by', 'Next review date'])
RA_TABLE = ('Hazards, risks and controls', 'table', (['Hazard', 'Who could be harmed and how', 'Existing controls', 'Risk (L × S)', 'Further controls needed', 'Residual risk', 'Action by / date'], [], 6))


def RA(rows):
    return ('Hazards, risks and controls', 'table', (['Hazard', 'Who could be harmed and how', 'Controls', 'Risk (L × S)', 'Further controls needed', 'Action by / date'], rows, 3))


NEW = {}


def _n(tid, title, cat, industries, plan, purpose, sections):
    NEW[tid] = {'title': title, 'category': cat, 'industries': industries, 'plan': plan, 'purpose': purpose, 'sections': sections}


_n('stp_general_work_permit', 'General Work Permit', 'permits', ['all'], 'free', '', None)   # rendered from the permit catalogue
_n('stp_work_at_height_permit', 'Work at Height Permit', 'permits', ['all'], 'basic', '', None)
_n('stp_coshh_assessment', 'Hazardous Substance (COSHH) Assessment', 'assessments', ['all'], 'basic',
   'Assess the risk from a hazardous substance used in a task and record the controls (COSHH / hazardous chemical risk assessment).', [
       DETAILS,
       ('Substance and task', 'fields', ['Product name and supplier', 'Hazard classification (GHS pictograms, H statements)', 'Safety data sheet date', 'Task and how the substance is used',
                                         'Amount used and how often', 'Form (liquid, powder, gas, fume, dust)', 'Workplace exposure limit (if any) and source']),
       ('Routes of exposure', 'check', ['Inhalation of vapour, dust, mist or fume', 'Skin contact', 'Eye contact', 'Swallowing (hand to mouth)', 'Injection or cuts']),
       ('People at risk', 'check', ['Operators doing the task', 'Others nearby', 'Cleaners and maintenance staff', 'Pregnant or young workers', 'People with asthma or skin conditions']),
       ('Controls (in order: eliminate, substitute, engineer, organise, PPE)', 'table', (['Control', 'In place?', 'Comments'], [
           ['Can the substance or task be eliminated or replaced by a safer one?', '', ''], ['Enclosure or closed transfer', '', ''], ['Local exhaust ventilation (tested within 14 months)', '', ''],
           ['Smallest quantity, limited time, limited number of people', '', ''], ['Storage and segregation as SDS section 7', '', ''], ['Gloves (type and breakthrough time)', '', ''],
           ['Eye and face protection', '', ''], ['Respiratory protection (type, face-fit tested)', '', ''], ['Washing facilities, eyewash, first aid', '', '']])),
       ('Monitoring and health surveillance', 'fields', ['Exposure monitoring needed? Results', 'Health surveillance needed? Type and frequency']),
       ('Emergency arrangements', 'fields', ['Spill response', 'First aid measures (SDS section 4)', 'Fire-fighting (SDS section 5)', 'Waste disposal']),
       ('Risk rating', 'matrix', None),
       ('Assessment result and sign-off', 'sign', ['Assessor', 'Supervisor / manager', 'Workers briefed (names on the attendance list)']),
   ])
_n('stp_manual_handling_assessment', 'Manual Handling Risk Assessment', 'assessments', ['all'], 'free',
   'Assess lifting, carrying, pushing and pulling tasks using the task, individual, load and environment (TILE) approach.', [
       DETAILS, ('Task description', 'fields', ['Task', 'Weight of the load (kg)', 'Distance carried (m)', 'How often (per hour / shift)', 'Number of people doing it']),
       ('Task', 'check', ['Load held away from the body', 'Twisting, stooping or reaching upwards', 'Large vertical movement (floor to above shoulder)', 'Long carrying distances',
                          'Strenuous pushing or pulling', 'Frequent or prolonged effort, too few rest breaks']),
       ('Individual', 'check', ['Task needs unusual strength or height', 'Pregnant worker, young worker or health condition', 'Training in safe handling given']),
       ('Load', 'check', ['Heavy, bulky or hard to grip', 'Unstable or contents move', 'Sharp, hot or otherwise harmful']),
       ('Environment', 'check', ['Space constraints', 'Uneven, slippery or unstable floors', 'Changes in floor level or stairs', 'Poor lighting, heat or cold', 'Strong air movement']),
       ('Controls', 'table', (['Measure (avoid, mechanise, reduce load, improve layout, train)', 'By whom', 'By when'], [], 5)),
       ('Risk rating', 'matrix', None), ('Sign-off', 'sign', ['Assessor', 'Manager', 'Employee representative']),
   ])
_n('stp_lone_working_assessment', 'Lone Working Risk Assessment and Procedure', 'assessments', ['all'], 'free',
   'Assess work done alone or out of sight and agree how the lone worker stays in contact and gets help.', [
       DETAILS, ('Lone working activity', 'fields', ['Person / role', 'Location and time of work', 'Duration', 'Why the work is done alone']),
       RA([['Sudden illness or injury with no one to help', 'Lone worker: delay in first aid', 'Check-in schedule, man-down alarm, first aid training', '', '', ''],
           ['Violence or aggression', 'Lone worker', 'No cash handling, panic alarm, avoid lone visits to known risks', '', '', ''],
           ['High-risk work alone (height, electricity, confined space)', 'Lone worker', 'Not allowed alone: two-person rule', '', '', '']]),
       ('Contact arrangements', 'fields', ['Check-in method (call, app, radio)', 'Check-in interval', 'Who monitors the check-ins', 'What happens when a check-in is missed (steps and times)',
                                           'Emergency contact numbers']),
       ('Work the lone worker must not do', 'list', ['Entry into confined spaces', 'Live electrical work', 'Work at height without a second person', 'Any task the risk assessment says needs two people']),
       ('Sign-off', 'sign', ['Lone worker', 'Supervisor', 'Assessor']),
   ])
_n('stp_lifting_plan', 'Lifting Plan', 'plans', ['all'], 'basic', 'Plan a lifting operation: the load, the equipment, the people and the method.', [
    DETAILS, ('Load', 'fields', ['Description of the load', 'Weight including rigging (kg / t)', 'Centre of gravity known? How', 'Lifting points certified?', 'Dimensions']),
    ('Equipment', 'fields', ['Crane or lifting machine (make, model, ID)', 'Configuration (boom length, counterweight, outriggers)', 'Maximum radius and capacity at that radius',
                              'Percentage of capacity used', 'Lifting accessories (slings, shackles) with certificates', 'Ground bearing pressure and mats']),
    ('People', 'table', (['Role', 'Name', 'Competence / card'], [['Appointed person (planner)', '', ''], ['Lift supervisor', '', ''], ['Crane operator', '', ''],
                                                              ['Slinger / signaller', '', '']])),
    ('Method', 'list', ['Exclusion zone below and around the load marked', 'Communication method (radio channel or hand signals)', 'Tag lines used', 'Wind speed limit and how it is measured',
                        'Sequence of the lift step by step', 'Landing area prepared', 'Stop-the-lift rules']),
    ('Hazards and controls', 'table', (['Hazard', 'Control'], [['Overturning or overload', 'Capacity checked at maximum radius, outriggers on mats'],
                                                              ['Overhead power lines', 'Safe clearance distance, goal posts or spotter'], ['Dropped load', 'Certified rigging, exclusion zone'],
                                                              ['Wind', 'Stop above the agreed wind limit']], 3)),
    ('Approval', 'sign', ['Appointed person', 'Lift supervisor', 'Crane operator']),
])
_n('stp_fire_risk_assessment', 'Fire Risk Assessment', 'assessments', ['all'], 'basic', 'Identify fire hazards and people at risk, and check the fire precautions of a building or area.', [
    DETAILS, ('Premises', 'fields', ['Building / area', 'Use of the premises', 'Number of floors and occupants', 'Occupants with mobility or other needs', 'Responsible person']),
    ('Sources of ignition', 'check', ['Electrical equipment tested and in good condition', 'Smoking controlled', 'Hot work controlled by permit', 'Heaters and cooking equipment managed',
                                      'Arson risk (rubbish stored away from the building)']),
    ('Sources of fuel', 'check', ['Flammable liquids and gases stored correctly', 'Waste and packaging removed regularly', 'Furniture and furnishings', 'Storage kept away from escape routes']),
    ('Fire precautions', 'check', ['Fire detection and alarm tested weekly', 'Emergency lighting tested monthly', 'Escape routes clear and signed', 'Fire doors close fully and are not wedged',
                                   'Fire extinguishers serviced and of the right type', 'Fire drills held and recorded', 'Fire wardens appointed and trained']),
    ('Findings and actions', 'table', (['Finding', 'Action', 'Priority', 'By whom', 'By when'], [], 6)),
    ('Sign-off', 'sign', ['Fire risk assessor', 'Responsible person']),
])
_n('stp_dse_assessment', 'Workstation (DSE) Assessment', 'assessments', ['all'], 'free', 'Check a computer workstation set-up with the person who uses it.', [
    DETAILS, ('User', 'fields', ['Name', 'Hours a day at the screen', 'Any discomfort reported (eyes, neck, back, wrists)']),
    ('Workstation checklist', 'check', ['Screen top at or slightly below eye level, an arm\'s length away', 'Chair adjusted: feet flat, thighs horizontal, back supported', 'Keyboard and mouse close, wrists straight',
                                        'Enough desk space and leg room', 'No glare or reflections on the screen', 'Laptop used with a separate keyboard and stand for long periods',
                                        'Regular breaks or changes of activity', 'Eye test offered']),
    ('Actions', 'table', (['Action', 'By whom', 'By when'], [], 4)), ('Sign-off', 'sign', ['User', 'Assessor']),
])
_n('stp_ppe_matrix', 'PPE Matrix', 'records', ['all'], 'free', 'Show which personal protective equipment each task or area needs.', [
    DETAILS, ('PPE by task or area', 'table', (['Task / area', 'Head', 'Eyes / face', 'Hearing', 'Hands', 'Feet', 'Body / hi-vis', 'Respiratory', 'Fall protection'], [], 10)),
    ('Notes', 'list', ['PPE is the last line of defence: use it with the other controls in the risk assessment', 'Respiratory protection needs face-fit testing',
                       'Replace damaged or expired PPE', 'Train people in use, care and storage']),
    ('Approval', 'sign', ['HSE manager']),
])
_n('stp_environmental_aspects_register', 'Environmental Aspects and Impacts Register', 'records', ['all'], 'basic',
   'List the environmental aspects of your activities, their impacts and how significant they are (ISO 14001 clause 6.1.2 approach).', [
       DETAILS, ('Aspects and impacts', 'table', (['Activity', 'Aspect', 'Impact', 'Condition (normal / abnormal / emergency)', 'Severity (1-5)', 'Likelihood (1-5)', 'Significant?', 'Controls', 'Legal requirement'], [
           ['Vehicle and plant use', 'Fuel combustion', 'Air pollution, greenhouse gases', 'Normal', '', '', '', '', ''],
           ['Fuel and chemical storage', 'Spill or leak', 'Soil and water contamination', 'Emergency', '', '', '', '', ''],
           ['Waste generation', 'General and hazardous waste', 'Land use, pollution', 'Normal', '', '', '', '', ''],
           ['Electricity use', 'Energy consumption', 'Resource use, greenhouse gases', 'Normal', '', '', '', '', '']], 6)),
       ('Significance rule', 'p', 'Mark an aspect significant when severity × likelihood is 12 or more, or when a legal requirement or interested party concern applies.'),
       ('Review', 'sign', ['Environmental coordinator', 'Manager']),
   ])
_n('stp_legal_register', 'Legal and Other Requirements Register', 'records', ['all'], 'basic', 'List the laws, permits and other requirements that apply to your operations and how you comply.', [
    DETAILS, ('Requirements', 'table', (['Law / requirement', 'Section', 'What it requires of us', 'Applies to', 'How we comply', 'Owner', 'Last checked', 'Compliant?'], [], 10)),
    ('Review', 'p', 'Check the register at least once a year and when laws, activities or sites change.'), ('Sign-off', 'sign', ['Compliance owner', 'Manager']),
])
_n('stp_management_of_change', 'Management of Change Form', 'records', ['all'], 'basic', 'Assess and approve a change to plant, process, people or procedures before it is made.', [
    DETAILS, ('Proposed change', 'fields', ['Description of the change', 'Reason', 'Temporary or permanent (end date if temporary)', 'Area / equipment affected', 'Requested by']),
    ('Impact screening', 'check', ['Process safety (pressures, temperatures, chemicals)', 'Health and safety of people', 'Environment', 'Quality', 'Drawings and documents to update',
                                   'Training needed', 'Legal or permit conditions']),
    ('Risk assessment', 'table', (['Hazard introduced by the change', 'Control', 'Risk after control'], [], 4)),
    ('Actions before start-up', 'table', (['Action', 'Owner', 'Done'], [['Pre-start-up safety review', '', '☐'], ['Documents and drawings updated', '', '☐'], ['People trained', '', '☐']], 2)),
    ('Approval', 'sign', ['Change owner', 'Technical authority', 'HSE', 'Operations manager']),
])
_n('stp_take5', 'Take 5 / Point-of-Work Risk Assessment', 'assessments', ['all'], 'free', 'A quick check by the work party before starting a task, and whenever conditions change.', [
    ('Task', 'fields', ['Task and location', 'Name(s)', 'Date and time']),
    ('1. Stop and think', 'check', ['I understand the task and the procedure', 'I have the right tools, equipment and PPE', 'I am fit for work (not tired or unwell)']),
    ('2. Look for hazards', 'check', ['Moving machinery or vehicles', 'Height or falling objects', 'Electricity or stored energy', 'Hazardous substances', 'Hot work or fire', 'Weather or environment', 'Other people working nearby']),
    ('3. Assess and control', 'table', (['Hazard found', 'Control I will use'], [], 4)),
    ('4. Am I safe to start?', 'p', 'If any hazard is not controlled, stop and talk to your supervisor. Everyone has the right to stop unsafe work.'),
    ('Sign-off', 'sign', ['Worker', 'Supervisor (if a hazard was found)']),
])
_n('stp_first_aid_needs', 'First Aid Needs Assessment', 'assessments', ['all'], 'free', 'Work out the first aiders, kits and facilities a site needs.', [
    DETAILS, ('Workplace', 'fields', ['Number of people per shift', 'Hazard level of the work (low / higher)', 'Shifts and lone or remote work', 'Distance and time to emergency services',
                                     'Visitors or members of the public', 'History of injuries and illness']),
    ('Provision', 'table', (['Item', 'Number needed', 'Location', 'Checked by'], [['Trained first aiders', '', '', ''], ['Appointed persons', '', '', ''], ['First aid kits', '', '', ''],
                                                                                 ['Eyewash stations', '', '', ''], ['Defibrillator (AED)', '', '', ''], ['First aid room', '', '', '']])),
    ('Arrangements', 'list', ['Names of first aiders displayed', 'Kits checked monthly and restocked', 'Injuries recorded in the accident book', 'Training refreshed before certificates expire']),
    ('Sign-off', 'sign', ['Assessor', 'Manager']),
])
_n('stp_electrical_isolation_certificate', 'Electrical Isolation Certificate', 'permits', ['all'], 'basic', 'Record the isolation, proving dead and earthing of electrical equipment before work.', [
    DETAILS, ('Equipment', 'fields', ['Equipment / circuit', 'Voltage', 'Work to be done', 'Related permit number']),
    ('Isolation points', 'table', (['Isolation point', 'Method (switch, fuse removed, breaker racked out)', 'Lock number', 'Danger tag fitted'], [], 4)),
    ('Proving dead', 'check', ['Voltage indicator proved on a known live source', 'Circuit tested dead at the point of work', 'Voltage indicator proved again after the test', 'Earths applied where required']),
    ('Stored energy', 'check', ['Capacitors discharged', 'Back-feeds (generators, UPS, solar) isolated']),
    ('Isolation', 'sign', ['Isolating authority', 'Person in charge of the work']),
    ('Restoration', 'sign', ['Work complete and people clear', 'Locks and earths removed by', 'Equipment re-energised by']),
])
_n('stp_heat_stress_plan', 'Heat Stress Management Plan', 'plans', ['all'], 'free', 'Prevent heat illness for people working in hot conditions.', [
    DETAILS, ('Assessment', 'fields', ['Work and location', 'Heat measure used (temperature and humidity, WBGT or heat index) and source', 'Workload (light / moderate / heavy)', 'Clothing and PPE worn']),
    ('Controls', 'check', ['Work-rest schedule set by heat level', 'Cool drinking water close to the work (about a cup every 15-20 minutes)', 'Shade or cool rest area',
                           'Heavy work moved to cooler hours', 'New and returning workers acclimatised gradually', 'Buddy system to watch for symptoms', 'Workers trained in signs of heat illness']),
    ('Signs of heat illness and first aid', 'table', (['Condition', 'Signs', 'Action'], [['Heat exhaustion', 'Heavy sweating, weakness, dizziness, nausea', 'Move to shade, cool, give water, rest, watch'],
                                                                                         ['Heat stroke (emergency)', 'Confusion, hot skin, collapse, fits', 'Call emergency services, cool the person rapidly']])),
    ('Sign-off', 'sign', ['Supervisor', 'HSE']),
])
_n('stp_journey_management_plan', 'Journey Management Plan', 'plans', ['all'], 'basic', 'Plan road journeys to reduce driving risk and know where drivers are.', [
    DETAILS, ('Journey', 'fields', ['Driver(s) and licence check', 'Vehicle and pre-trip inspection', 'From / to and route', 'Departure and expected arrival', 'Rest stops (at least every 2 hours)',
                                   'Night driving or high-risk sections']),
    ('Checks', 'check', ['Driver rested and fit to drive', 'Vehicle inspection done (tyres, lights, brakes, fluids)', 'Seat belts for all occupants', 'Phone not used while driving',
                         'Emergency kit and first aid kit in the vehicle', 'Journey manager knows the route and times']),
    ('Communication', 'fields', ['Journey manager and number', 'Check-in points and times', 'Action if a check-in is missed']),
    ('Approval', 'sign', ['Driver', 'Journey manager']),
])
_n('stp_training_matrix', 'Training Matrix', 'records', ['all'], 'free', 'Show the training each role needs and who has it.', [
    DETAILS, ('Training by person', 'table', (['Name', 'Role', 'Induction', 'First aid', 'Fire warden', 'Manual handling', 'Work at height', 'Permit to work', 'Other', 'Next due'], [], 10)),
    ('Key', 'p', 'Write the completion date in each box; leave blank if not needed. Highlight training that is overdue or due in the next 30 days.'),
    ('Approval', 'sign', ['Training coordinator']),
])
_n('stp_confined_space_rescue_plan', 'Confined Space Rescue Plan', 'plans', ['all'], 'basic', 'Plan how a person will be rescued from a confined space before anyone enters.', [
    DETAILS, ('Space', 'fields', ['Space and location', 'Entry point size and depth', 'Hazards inside', 'Permit number']),
    ('Rescue method', 'check', ['Non-entry rescue possible (harness and retrieval line with tripod / winch)', 'Entry rescue team trained and equipped', 'Breathing apparatus available for rescuers',
                                'Rescue equipment inspected', 'Rescue rehearsed for this space']),
    ('Roles', 'table', (['Role', 'Name'], [['Attendant (never enters)', ''], ['Rescue leader', ''], ['Rescuers', ''], ['First aider', '']])),
    ('Emergency steps', 'list', ['Attendant raises the alarm and does not enter', 'Start non-entry retrieval if possible', 'Call the rescue team and emergency services', 'Ventilate the space and test the atmosphere',
                                 'Give first aid and hand over to medical services']),
    ('Approval', 'sign', ['Entry supervisor', 'Rescue leader']),
])
_n('stp_hazard_register', 'Hazard Register', 'records', ['all'], 'free', 'Keep one list of the hazards at a site, their risk and their controls.', [
    DETAILS, ('Hazards', 'table', (['No.', 'Area / activity', 'Hazard', 'Consequence', 'Risk before controls', 'Controls', 'Residual risk', 'Owner', 'Review date'], [], 10)),
    ('Risk rating', 'matrix', None), ('Review', 'sign', ['Register owner', 'Manager']),
])
_n('stp_fall_protection_plan', 'Fall Protection Plan', 'plans', ['all'], 'basic', 'Plan how falls are prevented and how a fallen worker is rescued for work at height.', [
    DETAILS, ('Work at height', 'fields', ['Task and location', 'Height of the work (m)', 'Duration', 'Number of workers']),
    ('Hierarchy of controls', 'check', ['Avoid work at height (work from the ground, prefabricate)', 'Collective protection: guard rails, scaffolds, MEWPs, nets',
                                        'Personal fall restraint (prevents reaching the edge)', 'Personal fall arrest (harness, lanyard, anchor rated for the load)']),
    ('Equipment', 'table', (['Equipment', 'Inspection date', 'Inspected by'], [['Harnesses', '', ''], ['Lanyards / self-retracting lifelines', '', ''], ['Anchor points', '', '']], 2)),
    ('Rescue plan', 'list', ['Rescue method and equipment at the work area', 'Rescue to be completed quickly to avoid suspension trauma', 'Rescue team trained and practised', 'Emergency contacts']),
    ('Approval', 'sign', ['Supervisor', 'HSE']),
])
_n('stp_bloodborne_pathogens_plan', 'Bloodborne Pathogens Exposure Control Plan', 'plans', ['healthcare', 'all'], 'basic',
   'Protect staff who may be exposed to blood or other potentially infectious materials.', [
       DETAILS, ('Exposure determination', 'table', (['Job role', 'Tasks with possible exposure'], [], 5)),
       ('Controls', 'check', ['Sharps containers at the point of use', 'Safety-engineered sharps devices', 'No recapping of needles', 'Gloves, eye protection and gowns available',
                              'Hand hygiene facilities', 'Spill kits for blood and body fluids', 'Regulated waste segregated and labelled']),
       ('Vaccination', 'fields', ['Hepatitis B vaccination offered to exposed staff', 'Record of acceptance or refusal']),
       ('After an exposure', 'list', ['Wash the wound or flush the eyes at once', 'Report straight away to the supervisor and occupational health', 'Post-exposure evaluation and treatment as soon as possible',
                                      'Record the incident and the device involved', 'Follow-up testing as advised']),
       ('Training and review', 'fields', ['Training at start and every year', 'Plan reviewed every year']), ('Approval', 'sign', ['Infection control lead', 'Manager']),
   ])
_n('stp_mewp_checklist', 'MEWP Pre-Use Inspection Checklist', 'checklists', ['all'], 'free', 'Daily pre-use check of a mobile elevating work platform (boom or scissor lift).', [
    ('Machine', 'fields', ['Make, model and ID', 'Thorough examination date (in date?)', 'Operator and licence', 'Date']),
    ('Pre-use checks', 'check', ['Ground conditions firm and level, no holes or overhead hazards', 'Tyres, wheels and outriggers in good condition', 'No hydraulic leaks', 'Guard rails and gate secure',
                                 'Harness anchor point in the basket', 'Ground and platform controls work', 'Emergency lowering works', 'Tilt alarm and limit switches work', 'Safe working load sign visible']),
    ('Result', 'fields', ['Safe to use? If not, tagged out and reported to']), ('Sign-off', 'sign', ['Operator']),
])
_n('stp_ladder_inspection', 'Ladder Inspection Checklist', 'checklists', ['all'], 'free', 'Pre-use and periodic check of ladders and stepladders.', [
    ('Ladder', 'fields', ['Ladder ID and type', 'Location', 'Date', 'Inspected by']),
    ('Checks', 'check', ['Stiles not bent, cracked or damaged', 'Rungs or steps secure and not worn', 'Feet present and in good condition', 'Locking bars and hinges work (stepladders)',
                         'No paint or contamination hiding defects', 'Label with rating legible', 'Suitable for the task (short duration, low risk)']),
    ('Result', 'fields', ['Fit for use? If not, removed and labelled "Do not use"']), ('Sign-off', 'sign', ['Inspector']),
])
_n('stp_housekeeping_inspection', 'Housekeeping Inspection Checklist', 'checklists', ['all'], 'free', 'Regular check that the workplace is clean, tidy and free of slip and trip hazards.', [
    ('Inspection', 'fields', ['Area', 'Date', 'Inspected by']),
    ('Checks', 'check', ['Walkways and exits clear', 'Floors clean, dry and free of spills', 'Cables and hoses routed safely', 'Materials stored and stacked safely', 'Waste bins emptied, waste segregated',
                         'Lighting working', 'Fire extinguishers and first aid kits accessible', 'Signs and markings visible']),
    ('Actions', 'table', (['Finding', 'Action', 'By whom', 'By when'], [], 4)), ('Sign-off', 'sign', ['Inspector', 'Area supervisor']),
])


def new_html(tid, title=''):
    spec = NEW[tid]
    if tid == 'stp_general_work_permit':
        return permit_html('general_get_permit_templates_safety_hold', title or spec['title'])
    if tid == 'stp_work_at_height_permit':
        P.setdefault('_wah', {'base': 'work_at_height', 'desc': 'Work where a person could fall a distance liable to cause injury: roofs, platforms, ladders, scaffolds and edges.',
                              'hazards': [], 'prec': [], 'ppe': [], 'docs': []})
        return permit_html('_wah', title or spec['title'])
    return build(title or spec['title'], spec['purpose'], spec['sections'])


# ------------------------------------------------------------------------------------------------ risk assessment wrapper
RA_INTRO = [DETAILS, ('Scope', 'fields', ['Activity or area covered', 'Equipment and substances involved', 'Who could be harmed (workers, contractors, visitors, public)'])]
RA_OUTRO = [('Risk rating guide', 'matrix', None), ('Further actions', 'table', (['Action', 'Owner', 'Due date', 'Done'], [], 5)),
            ('Review and sign-off', 'sign', ['Assessor', 'Supervisor / manager', 'Workers briefed'])]


def ra_html(original):
    head = build('', 'Assess the hazards of this activity, the controls in place and what more is needed.', RA_INTRO)
    tail = build('', 'Agree further actions and keep this assessment under review.', RA_OUTRO).replace('<h2>1. ', '<h2>').replace('<h2>2. ', '<h2>').replace('<h2>3. ', '<h2>')
    return head.replace(f'<p class="note">{_e(NOTE)}</p></div>', '</div>') + '<h2>Hazards, risks and controls</h2>' + str(original) + tail


def _text_len(c):
    """Length of the real text of a template (box-drawing characters, tags and spaces removed)."""
    if callable(c):
        return 10 ** 6
    t = re.sub(r'<[^>]+>', ' ', str(c or ''))
    t = re.sub(r'[\u2500-\u257f\s]+', ' ', t)
    return len(t.strip())


def register(hub):
    """Put the library into the document hub (idempotent). Returns how many templates were set."""
    T = getattr(hub, 'templates', None)
    if not isinstance(T, dict) or getattr(hub, '_stp_library', False):
        return 0
    n = 0
    for tid in P:
        if tid.startswith('_'):
            continue
        cur = T.get(tid) or {}
        if True:   # every listed permit gets the full catalogue permit (the old ones were empty or a few lines)
            T[tid] = {**cur, 'industry': cur.get('industry') or tid.split('_')[0], 'type': 'permit', 'name': cur.get('name') or tid.split('_get_')[-1],
                      'content': (lambda tid=tid: (lambda **kw: permit_html(tid, kw.get('title') or '')))(), 'class': 'StpLibrary'}
            n += 1
    for tid, spec in NEW.items():
        T[tid] = {'industry': 'general', 'type': spec['category'], 'name': spec['title'], 'class': 'StpLibrary',
                  'content': (lambda tid=tid: (lambda **kw: new_html(tid, kw.get('title') or '')))()}
        n += 1
    for tid, cur in list(T.items()):
        if '_risk_assessments_' in tid and isinstance(cur, dict) and isinstance(cur.get('content'), str) and len(cur['content']) < 3000 and tid not in P:
            orig = cur['content']
            T[tid] = {**cur, 'content': (lambda orig=orig: (lambda **kw: ra_html(orig)))()}
            n += 1
    hub._stp_library = True
    return n


def catalogue():
    """New documents for the page registry."""
    return [{'id': k, 'label': v['title'], 'category': v['category'], 'industries': v['industries'], 'plan': v['plan']} for k, v in NEW.items()]
