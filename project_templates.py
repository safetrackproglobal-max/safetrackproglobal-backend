"""Ready-made project templates: phases, activities, risks with controls, permits, training, and the kinds of site such a project has (pure data and rules, no database, no AI).

A template is a starting point. The plan it makes is marked as written by the team, is not reviewed, and every line can be changed.
Sites have no place in a template: the user marks each one on the map, because a guessed place would be watched with the wrong weather.
"""
import hse_planner as hp

# kind of work -> permit, conditions, training, emergency (scenario, first actions, equipment), PPE. Keys are those of hse_planner.WORK_TYPES.
WORK = {
    'lifting': ('Lifting permit', ['Lift plan approved', 'Crane, slings and hooks inspected and in date', 'Ground checked for the load of the crane', 'Area under the load closed', 'Wind measured and under the limit of the crane'],
                'Rigger, signaller and crane operator', ('Dropped load or crane tipping', ['Stop all lifting and keep people away', 'Call for help and give first aid', 'Nobody touches the crane until it is checked'], ['First aid kit', 'Barriers']), None),
    'work_at_height': ('Work at height permit', ['Guard rails or a platform come first, harness last', 'Anchor points checked', 'Tools tied', 'Area below closed', 'Rescue plan ready'], 'Work at height',
                       ('Person hanging in a harness', ['Call the rescue team at once', 'Bring the person down within minutes', 'Call an ambulance, also when the person feels well'], ['Rescue kit', 'Platform or ladder']), ('Full body harness with double lanyard', 'Work at height')),
    'scaffolding': ('Scaffold permit', ['Built by trained scaffolders', 'Inspected before first use, every 7 days and after bad weather', 'Tag shows that it is safe to use'], 'Scaffold erection and inspection',
                    ('Scaffold collapse', ['Keep everybody away', 'Count people', 'Call the rescue service'], ['Barriers', 'First aid kit']), None),
    'confined_space': ('Confined space entry permit', ['Space isolated, emptied and ventilated', 'Gas test before entry and while people are inside', 'Attendant at the entrance all the time', 'Rescue team and equipment ready'], 'Confined space entry and attendant',
                       ('Person unwell in a confined space', ['Nobody goes in without breathing air', 'Call the rescue team', 'Bring the person out with the winch', 'Keep the ventilation running'], ['Tripod and winch', 'Breathing air', 'Gas detector']), ('Personal gas detector', 'Confined space entry')),
    'hot_work': ('Hot work permit', ['Burnable material removed or covered within 11 m', 'Gas test where flammable gas is possible', 'Extinguisher next to the work', 'Fire watch during the work and at least 60 minutes after'], 'Hot work and fire watch',
                 ('Fire', ['Raise the alarm', 'Use an extinguisher only when it is small and your way out is free', 'Go to the meeting point and count people', 'Call the fire service'], ['Extinguishers', 'Fire blankets']), ('Welding helmet, gloves and flame resistant clothing', 'Hot work')),
    'excavation': ('Excavation permit', ['Buried services found and marked', 'Sides sloped, stepped or supported', 'Spoil and vehicles kept away from the edge', 'Ladder within reach', 'Inspected every day and after rain'], 'Excavation and trench safety',
                   ('Trench collapse', ['Keep everybody out of the trench', 'Call the rescue service', 'Stop vehicles and pumps near the edge'], ['Shoring', 'Shovels', 'First aid kit']), None),
    'electrical': ('Electrical work permit', ['Work on dead equipment', 'Locked, tagged and tested', 'Only authorised people'], 'Electrical safety for authorised people',
                   ('Electric shock', ['Switch off before you touch the person', 'Call an ambulance and start resuscitation', 'Use the defibrillator'], ['Insulated rescue hook', 'Defibrillator']), ('Insulated gloves and arc rated clothing', 'Electrical work')),
    'isolation': ('Isolation certificate', ['All energy sources listed', 'Each person has an own lock', 'Zero energy proven'], 'Lockout and tagout', None, None),
    'line_breaking': ('Line breaking permit', ['Line isolated, drained and purged', 'Pressure proven to be zero', 'Product and its safety data sheet known'], 'Line breaking', ('Release of product or gas', ['Leave against the wind', 'Raise the alarm', 'Close the valve only when it is safe', 'Call the fire service'], ['Spill kit', 'Gas detector']),
                      ('Face shield and chemical gloves', 'Line breaking')),
    'pressure_test': ('Pressure test permit', ['Test pressure and limits written down', 'Gauges calibrated, relief valve fitted', 'Area closed during the test'], 'Pressure testing', None, None),
    'radiography': ('Radiography permit', ['Licensed company', 'Barrier at the calculated distance', 'Dose rate measured at the barrier', 'Work outside busy hours'], 'Radiation protection', ('Source does not return', ['Keep everybody outside the barrier', 'Call the radiation protection officer', 'Do not touch the source'], ['Dose rate meter', 'Barriers']), None),
    'diving': ('Diving permit', ['Diving company and team checked', 'Ship traffic, currents and water intakes controlled', 'Standby diver ready', 'Nearest decompression chamber known'], 'Certificates of the dive team', ('Diver in trouble', ['Send the standby diver', 'Call the medical service and the chamber', 'Keep the dive record'], ['Oxygen', 'Recovery equipment']), None),
    'coating': (None, [], 'Safe use of paints and solvents', ('Chemical in the eyes or on the skin', ['Rinse with water for 15 minutes', 'Take the safety data sheet to the doctor'], ['Eye wash', 'Safety data sheets']), ('Respirator for paint vapour', 'Painting and coating')),
    'blasting': (None, [], 'Abrasive blasting', None, ('Blasting hood with air supply', 'Blasting')),
}
ORDER = tuple(WORK)

# activity: title, or (title, kinds of work that need a permit, hazard, likelihood, severity, controls, likelihood after)
MOVE_IN = ('Mobilisation', 2, ['Set up offices, toilets, water and shade', 'Induct workers and check their certificates', 'Inspect plant and equipment on arrival',
                               ('Mark roads, walkways and parking', '', 'People hit by vehicles', 4, 5, ['Separate roads and walkways', 'One-way traffic without reversing', 'Signaller where vehicles must reverse', 'Speed limit and lights'], 2)])
MOVE_OUT = ('Demobilisation and handover', 1, [('Load and remove plant', 'lifting', 'Load or machine falls while loading', 3, 5, ['Flat, firm loading place', 'Lift plan for heavy pieces', 'People stay out of the loading area'], 1), 'Remove waste and temporary works', 'Hand over records and close actions'])

TEMPLATES = {
    'tank_farm': {
        'name': 'Tank farm or fuel depot', 'about': 'New tanks, pipes and filling points, or the repair of a depot.', 'industry': 'Oil and gas', 'type': 'Tank farm construction',
        'phases': [('Ground works', 4, [('Dig the tank foundations', 'excavation', 'Sides fall in, or a buried line is hit', 3, 5, ['Scan and mark buried services, hand dig near them', 'Slope or support the sides', 'Keep spoil and trucks 2 m from the edge', 'Inspect every day and after rain'], 1),
                                        ('Pour the concrete ring under each tank', '', 'Skin burns from wet concrete, trapped by the pump hose', 3, 3, ['Nobody at the end of a blocked hose', 'Gloves, boots and eye wash'], 2)]),
                   ('Tank erection', 10, [('Lift the shell plates', 'lifting', 'Plate swings in the wind and crushes people', 3, 5, ['Lift plan with the wind limit for plates', 'Tag lines and closed area', 'Stop when the measured wind reaches the limit'], 1),
                                          ('Weld the shell and the bottom', 'hot_work', 'Fire, fumes and burns', 4, 4, ['Extraction or fresh air inside the tank', 'Remove everything that burns', 'Fire watch for 60 minutes after the work'], 2),
                                          ('Work on the roof structure at height', 'work_at_height', 'Fall from the edge or through an opening', 3, 5, ['Guard rails before people go up', 'Covers on openings', 'Harness where rails are not possible', 'Rescue plan practised'], 1),
                                          ('X-ray the welds', 'radiography', 'Radiation dose to people nearby', 2, 5, ['Licensed company', 'Barrier and dose rate check', 'Work at night when the area is empty'], 1)]),
                   ('Coating and testing', 5, [('Blast and paint the tank inside (confined space)', 'confined_space', 'Solvent vapour, lack of oxygen, explosion', 3, 5, ['Forced ventilation all the time', 'Gas test before and during the work', 'Lamps and tools for explosive areas', 'Attendant and rescue team'], 1),
                                               ('Fill the tank for the water test', 'pressure_test', 'Foundation fails or the tank moves', 2, 5, ['Fill in steps and measure the settlement', 'Keep people out of the bund', 'Plan where the water goes'], 1)]),
                   ('Pipes and commissioning', 4, [('Connect to the live fuel line (line breaking)', 'line_breaking, isolation', 'Fuel release and fire', 3, 5, ['Isolate, drain and purge the line', 'Prove zero pressure', 'No hot work nearby', 'Fire team ready'], 1),
                                                   ('Energise pumps and the control system', 'electrical', 'Electric shock or arc flash', 2, 5, ['Test before first power', 'Lock and tag', 'Authorised people only'], 1)])],
        'sites': [('Tank area', 'tank_farm', 'area', ['lifting', 'hot_work', 'work_at_height', 'confined_space']), ('Pump station', 'station', 'point', ['electrical', 'lifting']), ('Loading bay', 'station', 'area', ['line_breaking', 'hot_work']), ('Site camp', 'camp', 'point', [])]},
    'pipeline': {
        'name': 'Pipeline', 'about': 'Gas, oil or water pipeline from route clearing to the pressure test.', 'industry': 'Oil and gas', 'type': 'Pipeline construction',
        'phases': [('Route and trench', 8, [('Clear the route', '', 'Hit by falling trees or machines', 3, 5, ['Two tree lengths distance', 'Trained machine operators', 'Agree with landowners and authorities first'], 1),
                                            ('Dig the trench', 'excavation', 'Trench collapse, buried services, falls at night', 3, 5, ['Scan and mark buried services', 'Slope or support the sides', 'Ladder every 7.5 m', 'Barriers and lights'], 1),
                                            ('String the pipes along the route with the crane', 'lifting', 'Pipe rolls or falls on people', 3, 5, ['Wedges on both sides', 'Vacuum lifter or checked slings', 'Nobody between pipe and machine'], 1)]),
                   ('Welding and lowering', 10, [('Weld the joints', 'hot_work', 'Burns, fumes, grass fire', 4, 4, ['Clear dry grass around the weld', 'Wind screen and extinguisher', 'Fire watch after the work'], 2), ('X-ray the joints', 'radiography', 'Radiation dose to people nearby', 2, 5, ['Licensed company', 'Barrier and dose rate check'], 1),
                                                 ('Coat the joints', '', 'Burns from hot coating, vapour', 3, 3, ['Gloves and face shield', 'Work with the wind in the back'], 2), ('Lower the pipe into the trench with side booms', 'lifting', 'Machine tips over, people crushed', 3, 5, ['Lowering plan with the number of machines', 'Nobody in the trench', 'Ground and edge checked'], 1)]),
                   ('Crossings', 4, [('Dig the road and river crossings', 'excavation', 'Traffic, water in the trench', 3, 5, ['Traffic plan approved', 'Pumps and a way out', 'Watch the river level'], 1)]),
                   ('Testing and backfill', 4, [('Backfill and restore the land (earthwork)', 'excavation', 'Machines near people', 3, 4, ['Separate people and machines', 'Signaller'], 2), ('Pressure test the sections', 'pressure_test', 'Pipe or hose bursts', 2, 5, ['Closed area along the section', 'Test heads and hoses with certificates', 'Nobody tightens under pressure'], 1),
                                                ('Connect to the live line (line breaking)', 'line_breaking, isolation', 'Release, fire or explosion', 2, 5, ['Isolate, purge and prove zero', 'Gas test all the time', 'Emergency plan agreed with the operator'], 1)])],
        'sites': [('Section 1', 'pipeline', 'route', ['excavation', 'lifting', 'hot_work']), ('Section 2', 'pipeline', 'route', ['excavation', 'lifting', 'hot_work']), ('River crossing', 'pipeline', 'point', ['excavation', 'lifting']), ('Valve station', 'station', 'point', ['line_breaking', 'electrical']), ('Pipe yard', 'camp', 'area', ['lifting'])]},
    'building': {
        'name': 'Building', 'about': 'Houses, offices or a hospital, from the foundation to the finish.', 'industry': 'Construction', 'type': 'Building construction',
        'phases': [('Foundations', 6, [('Dig the foundations', 'excavation', 'Sides fall in, or the next building moves', 3, 5, ['Design for the support of the sides', 'Survey of the next buildings', 'Edge protection and ladders'], 1), ('Place reinforcement and pour concrete', '', 'Open steel ends, pump hose moves', 3, 4, ['Caps on steel ends', 'Nobody at the end of a blocked hose'], 2)]),
                   ('Structure', 16, [('Lift formwork and steel with the tower crane', 'lifting', 'Load falls or hits people', 3, 5, ['Lift plan and crane inspection', 'No load above people', 'Stop at the wind limit of the crane'], 1),
                                      ('Work at the slab edge (height)', 'work_at_height', 'Fall from the edge', 4, 5, ['Edge protection goes up with each floor', 'Covers fixed on openings', 'Harness only where rails are not possible'], 1),
                                      ('Erect the scaffold', 'scaffolding', 'Scaffold falls or a person falls', 3, 5, ['Design and trained scaffolders', 'Ties as designed', 'Tag after each inspection'], 1)]),
                   ('Services and finish', 14, [('Install the electric system', 'electrical', 'Electric shock', 3, 5, ['Work on dead circuits', 'Lock and tag', 'Residual current protection on tools'], 1), ('Weld the pipes', 'hot_work', 'Fire in the unfinished building', 3, 5, ['Clear the area', 'Extinguisher and fire watch', 'Alarm that everybody hears'], 1),
                                                ('Install the facade (height)', 'work_at_height', 'Panels or people fall', 3, 5, ['Platform with a valid inspection', 'Closed area below', 'Stop in strong wind'], 1), ('Paint and seal', '', 'Solvent vapour', 3, 3, ['Water based products first', 'Open windows or extraction'], 1)])],
        'sites': [('Main building', 'building', 'area', ['lifting', 'work_at_height', 'scaffolding', 'excavation']), ('Material yard', 'other', 'area', ['lifting']), ('Site offices', 'camp', 'point', [])]},
    'road': {
        'name': 'Road works', 'about': 'A new road or the repair of a road with traffic next to it.', 'industry': 'Construction', 'type': 'Road construction',
        'phases': [('Traffic and earthworks', 8, [('Set up the traffic diversion', '', 'Workers hit by traffic', 4, 5, ['Traffic plan approved by the authority', 'Barriers, not only cones', 'Cushion truck for set-up and removal', 'High-visibility clothing'], 1),
                                                  ('Cut and fill (earthwork)', 'excavation', 'Machines hit people, slope slides', 3, 5, ['Separate people and machines', 'Slopes checked after rain', 'Cameras and alarms on machines'], 1)]),
                   ('Drains and bridges', 8, [('Dig the drain trenches', 'excavation', 'Trench collapse', 3, 5, ['Trench boxes', 'Ladder within reach', 'Inspect after rain'], 1), ('Lift the pipes and culverts', 'lifting', 'Load falls or the crane tips', 3, 5, ['Lift plan', 'Firm ground under the supports', 'Closed area'], 1)]),
                   ('Surface', 6, [('Lay hot asphalt', '', 'Burns, heat stress, fumes', 4, 4, ['Gloves, long sleeves and boots', 'Water, shade and breaks', 'Start early on hot days'], 2), ('Paint the lines', '', 'Hit by traffic', 3, 5, ['Closed lane with cushion truck', 'Work in quiet hours'], 1)])],
        'sites': [('Road section 1', 'road', 'route', ['excavation', 'lifting']), ('Road section 2', 'road', 'route', ['excavation', 'lifting']), ('Asphalt plant', 'plant', 'area', ['hot_work']), ('Quarry', 'quarry', 'area', ['excavation'])]},
    'shutdown': {
        'name': 'Plant shutdown', 'about': 'A short stop for cleaning, inspection and repair, with many crews at once.', 'industry': 'Manufacturing', 'type': 'Plant shutdown and maintenance',
        'phases': [('Shut down and isolate', 1, [('Stop, drain and purge the units (line breaking)', 'line_breaking', 'Release of product', 3, 5, ['Written shutdown steps', 'Gas tests', 'Only the operating team in the area'], 1), ('Isolate all energy (lockout)', 'isolation', 'Machine or line starts during the work', 3, 5, ['Isolation list for each unit', 'Own lock for each person', 'Prove zero energy'], 1)]),
                   ('Clean and inspect', 2, [('Clean and inspect vessels (confined space)', 'confined_space', 'Lack of oxygen or toxic gas', 3, 5, ['Cleaning from outside first', 'Gas test before and during entry', 'Attendant and rescue team'], 1), ('Erect scaffolds', 'scaffolding', 'Scaffold falls', 3, 5, ['Scaffold design', 'Tag after inspection'], 1)]),
                   ('Repair', 3, [('Weld repairs', 'hot_work', 'Fire or explosion', 3, 5, ['Gas test every shift', 'Cover drains', 'Fire watch for 60 minutes after the work'], 1), ('Change heavy parts with the crane', 'lifting', 'Load falls', 3, 5, ['Lift plan for each part', 'Closed area also on the floors below'], 1),
                                  ('Repair motors and panels (electrical)', 'electrical', 'Electric shock or arc flash', 3, 5, ['Dead, locked and tested', 'Authorised people only'], 1)]),
                   ('Test and start up', 1, [('Pressure test the repaired parts', 'pressure_test', 'Part bursts', 2, 5, ['Closed area', 'Relief valve', 'Raise the pressure in steps'], 1), ('Remove locks and start up', '', 'Somebody is still inside', 2, 5, ['All permits closed', 'People counted', 'Walk through before the start'], 1)])],
        'sites': [('Process unit', 'plant', 'area', ['confined_space', 'hot_work', 'lifting', 'scaffolding']), ('Workshop', 'plant', 'point', ['hot_work']), ('Crane yard', 'other', 'area', ['lifting'])]},
    'solar': {
        'name': 'Solar farm', 'about': 'Ground works, frames, panels and the grid connection.', 'industry': 'Power and energy', 'type': 'Solar farm construction',
        'phases': [('Ground works', 5, [('Level the ground and dig cable trenches', 'excavation', 'Buried services, machines near people', 3, 5, ['Scan and mark services', 'Separate people and machines'], 1), ('Drive the piles', '', 'Noise, trapped hands', 4, 3, ['Hearing protection', 'Nobody holds the pile by hand'], 2)]),
                   ('Frames and panels', 10, [('Mount frames and panels', '', 'Strain, heat stress, panels caught by the wind', 4, 4, ['Two people for each panel', 'Water, shade and breaks', 'Tie panels down and stop in strong wind'], 2), ('Lift the transformers', 'lifting', 'Load falls or the crane sinks', 2, 5, ['Lift plan', 'Ground check and mats'], 1)]),
                   ('Electric work', 6, [('Connect strings and inverters (electrical)', 'electrical', 'Shock from panels that are always live in daylight', 3, 5, ['Connectors never opened under load', 'Insulated gloves', 'Two people'], 1), ('Connect to the grid (electrical)', 'electrical, isolation', 'High voltage shock or arc flash', 2, 5, ['Switching plan agreed with the grid company', 'Lock, tag, test and earth'], 1)])],
        'sites': [('Panel field', 'plant', 'area', ['lifting', 'electrical', 'excavation']), ('Substation', 'station', 'point', ['electrical', 'lifting']), ('Store and camp', 'camp', 'point', ['lifting'])]},
    'jetty': {
        'name': 'Jetty or port works', 'about': 'Piles, deck and equipment next to or above the water.', 'industry': 'Maritime and ports', 'type': 'Jetty construction',
        'phases': [('Piling', 8, [('Lift and drive the piles', 'lifting', 'Pile falls, the barge moves', 3, 5, ['Lift plan for the barge crane', 'Limits for wind and waves', 'Closed area around the pile'], 1), ('Inspect the piles under water (diving)', 'diving', 'Drowning or pressure injury', 3, 5, ['Diving company and plan checked', 'No ships or lifting nearby', 'Standby diver'], 1)]),
                   ('Deck', 10, [('Lift the deck units with the crane', 'lifting', 'Unit falls on people or boats', 3, 5, ['Lift plan', 'Boats stay away'], 1), ('Work above the water (height)', 'work_at_height', 'Fall into the water', 4, 5, ['Guard rails first', 'Life jackets for everyone', 'Rescue boat with crew while people work'], 1), ('Weld the joints', 'hot_work', 'Fire, electric shock in wet places', 3, 4, ['Dry place to stand', 'Extinguisher', 'Gas test near fuel lines'], 2)]),
                   ('Equipment', 5, [('Install fenders, arms and lights with the crane', 'lifting', 'Load swings in the wind', 3, 5, ['Tag lines', 'Stop at the wind limit'], 1), ('Connect the electric system', 'electrical', 'Shock in wet places', 3, 5, ['Dead, locked and tested', 'Residual current protection'], 1)])],
        'sites': [('Jetty head', 'marine', 'area', ['lifting', 'work_at_height', 'hot_work']), ('Access trestle', 'marine', 'route', ['lifting', 'work_at_height']), ('Yard on land', 'other', 'area', ['lifting'])]},
    'demolition': {
        'name': 'Demolition', 'about': 'Taking down a building or plant, with the survey and the waste.', 'industry': 'Construction', 'type': 'Demolition',
        'phases': [('Survey and strip', 4, [('Survey for asbestos and hazardous materials', '', 'Asbestos fibres or lead dust', 3, 5, ['Survey by a qualified company before any work', 'Licensed removal where the law asks for it'], 1), ('Cut off gas, water and power (isolation)', 'isolation', 'Explosion, flood or shock', 2, 5, ['Written proof from each supply company', 'Test at the building'], 1),
                                            ('Strip the inside', '', 'Cuts, dust, falls through openings', 4, 3, ['Water against dust', 'Covers on openings', 'Respirators'], 2)]),
                   ('Take down', 6, [('Erect scaffold and protection fans', 'scaffolding', 'Scaffold loses its ties as the building goes', 3, 5, ['Ties removed only by plan', 'Inspection after each step'], 1), ('Cut steel with a torch', 'hot_work', 'Fire, steel under tension springs', 3, 5, ['Cut plan', 'Extinguisher and fire watch', 'Check paint for lead'], 1),
                                     ('Lift down heavy pieces', 'lifting', 'Piece is heavier than planned', 3, 5, ['Weigh or calculate each piece', 'Crane with reserve', 'Closed area'], 1), ('Pull down the structure with machines', '', 'Early collapse, flying pieces', 3, 5, ['Engineer plans the order', 'Distance of 1.5 times the height', 'Road closed', 'Water against dust'], 1)]),
                   ('Clear the ground', 3, [('Break out the foundations (excavation)', 'excavation', 'Buried services and tanks', 3, 5, ['Old drawings and a scan', 'Gas test at old tanks'], 1), ('Sort and remove waste', '', 'Dust, cuts, trucks', 3, 3, ['Sorting places marked', 'Waste papers for each load'], 1)])],
        'sites': [('Building to take down', 'building', 'area', ['lifting', 'scaffolding', 'hot_work', 'work_at_height']), ('Waste yard', 'other', 'area', ['lifting'])]},
}


def phases_of(t):
    return [MOVE_IN, *t['phases'], MOVE_OUT]


def _act(a):
    return a if isinstance(a, tuple) else (a, '', '', 0, 0, [], 0)


def _permits(keys):
    return [k.strip() for k in keys.split(',') if k.strip()]


def listing():
    out = []
    for k, t in TEMPLATES.items():
        acts = [_act(a) for _n, _w, rows in phases_of(t) for a in rows]
        out.append({'key': k, 'name': t['name'], 'about': t['about'], 'industry': t['industry'], 'weeks': sum(w for _n, w, _a in phases_of(t)), 'phases': [n for n, _w, _a in phases_of(t)], 'activities': len(acts),
                    'risks': sum(1 for a in acts if a[2]), 'permits': list(dict.fromkeys(WORK[p][0] for a in acts for p in _permits(a[1]))), 'sites': [s[0] for s in t['sites']]})
    return out


def plan(key, workforce=None):
    """The plan of a template, in the form of every other plan."""
    t, base, out = TEMPLATES[key], hp._starter_rows(), hp.own_plan('empty', workforce)
    rows, used, week = {'phases': [], 'hazards': []}, [], 1
    for name, weeks, acts in phases_of(t):
        acts, hold = [_act(a) for a in acts], []
        for title, perm, hazard, like, sev, controls, after in acts:
            kinds = _permits(perm)
            used += kinds or [k for k in hp.work_types(title) if k in ('coating', 'blasting')]
            hold += [f'{WORK[k][0]} approved before "{title}"' for k in kinds]
            if hazard:
                rows['hazards'].append({'phase': name, 'activity': title, 'hazard': hazard, 'who': 'The crew and people nearby', 'likelihood': like, 'severity': sev, 'controls': controls, 'likelihood_after': after, 'severity_after': sev,
                                        'responsible': 'Supervisor of the work', 'permit': '; '.join(WORK[k][0] for k in kinds)})
        rows['phases'].append({'name': name, 'start_week': week, 'duration_weeks': weeks, 'activities': [a[0] for a in acts], 'hse_requirements': ['Toolbox talk before each shift'] + (['Risk assessments and method statements known to the crew'] if hold else []),
                               'hold_points': hold or (['Risk assessments reviewed', 'First aid and emergency contacts in place'] if week == 1 else ['All permits closed']), 'deliverables': ['HSE plan', 'Induction records'] if week == 1 else ['Weekly HSE report']})
        week += weeks
    used = [k for k in ORDER if k in used]
    last = rows['phases'][-1]['name']
    rows['permits'] = [{'permit': WORK[k][0], 'when': f'Before {hp.WORK_LABEL[k]}', 'conditions': WORK[k][1], 'issuer': 'Authorised person of the site'} for k in used if WORK[k][0]]
    rows['training'] = base['training'] + [{'course': WORK[k][2], 'who': f'People who do {hp.WORK_LABEL[k]}', 'when': 'Before the work starts', 'refresh': 'As the law or the certificate says', 'evidence': 'Certificate'} for k in used]
    rows['emergency'] = [{'scenario': s, 'actions': a, 'equipment': e, 'lead': 'Supervisor until the emergency service takes over'} for s, a, e in [('Serious injury', ['Make the place safe', 'Call an ambulance and give first aid', 'Send somebody to the gate to guide it'], ['First aid kit', 'Stretcher'])] + [WORK[k][3] for k in used if WORK[k][3]]]
    rows['ppe'] = base['ppe'] + [{'item': WORK[k][4][0], 'activity': WORK[k][4][1], 'who': 'The crew of this work', 'specification': '', 'standard': '', 'workers': 0, 'qty_per_person': 1, 'replace_weeks': 0, 'notes': ''} for k in used if WORK[k][4]]
    rows['documents'] = [{**d, 'phase': last if d['kind'] == 'closeout' else rows['phases'][1]['name'] if d['phase'] == 'Main work' else 'Mobilisation'} for d in base['documents']]
    rows['toolbox'] = [{'title': f'{WORK[k][0] or hp.WORK_LABEL[k].capitalize()}: what must be ready', 'phase': next((p['name'] for p, x in zip(rows['phases'], phases_of(t)) if any(k in _permits(_act(a)[1]) for a in x[2])), rows['phases'][1]['name']), 'points': WORK[k][1]} for k in used if WORK[k][1]]
    for k in ('roles', 'inspections', 'welfare'):
        rows[k] = base[k]
    for sec, v in rows.items():
        out[sec] = hp.clean_rows(sec, v, keep_ids=False)
    everyone = {x['item'] for x in base['ppe']}
    for r in out['ppe']:
        r['workers'] = int(workforce or 0) if r['item'] in everyone else 0
    out['summary'] = f'Starting point made from the template "{t["name"]}". {t["about"]} A competent person changes it to fit this project, its country and its client before use.'
    out['assumptions'] = ['The times, risks and numbers are typical examples. Nothing of them is measured on your project.']
    out['key_risks'] = [f'{h["activity"]}: {h["hazard"].lower()}' for h in sorted(rows['hazards'], key=lambda h: -h['likelihood'] * h['severity'])[:6]]
    out['total_weeks'] = week - 1
    return out


def sites(key):
    """Sites to mark on the map: [{key, name, kind, shape, works}]."""
    return [{'key': f's{i + 1}', 'name': n, 'kind': k, 'shape': sh, 'works': w} for i, (n, k, sh, w) in enumerate(TEMPLATES[key]['sites'])]


def copy_plan(old, workforce=None):
    """The plan of an earlier project as a new one: same lines, new ids, nothing about stock, answers or reviews."""
    out = hp.own_plan('empty', workforce)
    for sec in hp.PLAN_SPEC:
        rows = old.get(sec)
        out[sec] = hp.clean_rows(sec, (rows if isinstance(rows, list) else [])[:hp.MAX_ROWS], keep_ids=False)
    for r in out['ppe']:
        r['in_stock'] = None
    for k in ('summary', 'key_risks', 'assumptions'):
        out[k] = old.get(k) or out[k]
    out['total_weeks'] = max([p['start_week'] + p['duration_weeks'] - 1 for p in out['phases']] or [1])
    return out
