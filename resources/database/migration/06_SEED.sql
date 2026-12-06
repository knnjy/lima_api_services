-- =====================================================================
-- LiMa: Health module, SYSTEM CATALOG SEED
-- Run AFTER lima_health_module_v2.sql (the tables must exist).
-- Insert-only and safe to rerun: existing rows are skipped (on conflict
-- do nothing). It includes the sample rows from the v2 script, so running
-- both never creates duplicates.
--
-- Seeds, in order:  symptom -> symptom_species -> vaccine -> medicine
--
-- IMPORTANT: this is SAMPLE data for development and the capstone defense.
--   * The serious / reportable flags are starting values, not official lists.
--     Confirm them with a veterinarian, the BAI or your LGU before real use.
--   * Medicines are generic names only. No doses and no withdrawal days are
--     stored, because they depend on the product label, route and species.
--     default_withdrawal_days stays null on purpose.
--   * Nothing here is treatment advice.
--
-- Species are matched on species.species_name (case-insensitive):
--   Swine, Cattle, Goat  -> matched directly
--   Chicken, Duck        -> 'poultry' symptoms are added for BOTH;
--                           poultry vaccines are tied to Chicken, and Duck
--                           has its own vaccine rows
-- If you add species (e.g. Carabao), add their names to the species_alias
-- lists below (they appear in the symptom_species and vaccine inserts).
--
-- Quick pre-check (uncomment): see your actual species names.
-- select species_id, species_name from public.species order by species_id;
-- =====================================================================

-- ---------------------------------------------------------------------
-- 1. symptom (name is the stable code used by the app)
-- ---------------------------------------------------------------------
insert into public.symptom (name, name_english, name_filipino, description)
values
  -- original 12
  ('fever',               'Fever',                         'Lagnat',                              'Body feels hot, animal is weak'),
  ('loss_of_appetite',    'Loss of appetite',              'Walang ganang kumain',                'Eats less or refuses feed'),
  ('lethargy',            'Lethargy',                      'Matamlay',                            'Weak, stays down, slow to move'),
  ('vomiting',            'Vomiting',                      'Pagsusuka',                           null),
  ('diarrhea',            'Diarrhea',                      'Pagtatae',                            'Watery or bloody droppings'),
  ('coughing',            'Coughing or labored breathing', 'Pag-ubo o hirap huminga',             null),
  ('nasal_discharge',     'Nasal discharge',               'Sipon',                               null),
  ('skin_discoloration',  'Red or purple skin patches',    'Pamumula o pagkulay-ube ng balat',    'Seen on ears, belly and legs'),
  ('sudden_death',        'Sudden death',                  'Biglaang pagkamatay',                 'Animals found dead without earlier signs'),
  ('egg_drop',            'Drop in egg production',        'Pagbaba ng itlog',                    null),
  ('limping_swelling',    'Limping or swollen legs',       'Pagkapiya o pamamaga ng binti',       null),
  ('bloating',            'Bloated belly',                 'Pagkabundat ng tiyan',                null),
  -- additional
  ('sneezing',            'Sneezing',                      'Pagbahin',                            null),
  ('eye_discharge',       'Eye discharge or watery eyes',  'Pagluluha o muta sa mata',            null),
  ('swollen_head_face',   'Swollen head or face',          'Pamamaga ng ulo o mukha',             'In birds, check comb, wattles and eyelids too'),
  ('weight_loss',         'Weight loss or poor growth',    'Pagpayat o mabagal na paglaki',       null),
  ('abortion_stillbirth', 'Abortion or stillbirth',        'Pagkalaglag o patay na ipinanganak',  null),
  ('skin_lesions',        'Skin sores, scabs or bumps',    'Sugat, langib o butlig sa balat',     null),
  ('itching_scratching',  'Itching or scratching',         'Pangangati',                          'May be mites or lice'),
  ('blisters_mouth_feet', 'Blisters in mouth or on feet',  'Paltos sa bibig o paa',               null),
  ('excessive_drooling',  'Excessive drooling',            'Labis na laway',                      null),
  ('swollen_udder',       'Swollen or hard udder',         'Namamagang suso (udder)',             null),
  ('paralysis_twisted_neck','Paralysis or twisted neck',   'Pagkaparalisa o pagkabaluktot ng leeg', null),
  ('bloody_droppings',    'Blood in droppings',            'Dugo sa dumi',                        null),
  ('trembling_incoordination','Trembling or staggering',   'Panginginig o pagsuray-suray',        null),
  ('ruffled_feathers',    'Ruffled feathers, huddling',    'Magulong balahibo, nagkukumpulan',    null),
  ('lumps_swelling',      'Lumps or swelling on the body', 'Bukol o pamamaga sa katawan',         null)
on conflict (name) do nothing;

-- ---------------------------------------------------------------------
-- 2. symptom_species (which species a symptom applies to + flags)
-- ---------------------------------------------------------------------
with species_alias (species_key, alias) as (
  values                              -- alias = lower(species.species_name)
    ('swine',   'swine'),
    ('poultry', 'chicken'),           -- poultry symptoms apply to Chicken ...
    ('poultry', 'duck'),              -- ... and Duck
    ('goat',    'goat'),
    ('cattle',  'cattle')
),
pairs (symptom_name, species_key, is_serious, is_reportable) as (
  values
    -- original rows
    ('fever',               'swine',   true,  false),
    ('fever',               'poultry', false, false),
    ('loss_of_appetite',    'swine',   false, false),
    ('loss_of_appetite',    'poultry', false, false),
    ('loss_of_appetite',    'goat',    false, false),
    ('loss_of_appetite',    'cattle',  false, false),
    ('lethargy',            'swine',   false, false),
    ('lethargy',            'poultry', false, false),
    ('lethargy',            'goat',    false, false),
    ('lethargy',            'cattle',  false, false),
    ('vomiting',            'swine',   true,  false),
    ('diarrhea',            'swine',   false, false),
    ('diarrhea',            'poultry', false, false),
    ('diarrhea',            'goat',    false, false),
    ('diarrhea',            'cattle',  false, false),
    ('coughing',            'swine',   false, false),
    ('coughing',            'poultry', true,  false),
    ('nasal_discharge',     'poultry', false, false),
    ('nasal_discharge',     'cattle',  false, false),
    ('skin_discoloration',  'swine',   true,  true),
    ('sudden_death',        'swine',   true,  true),
    ('sudden_death',        'poultry', true,  true),
    ('egg_drop',            'poultry', false, false),
    ('limping_swelling',    'swine',   false, false),
    ('limping_swelling',    'cattle',  false, false),
    ('bloating',            'goat',    true,  false),
    ('bloating',            'cattle',  true,  false),
    -- additional rows
    ('sneezing',            'swine',   false, false),
    ('sneezing',            'poultry', false, false),
    ('eye_discharge',       'poultry', false, false),
    ('eye_discharge',       'goat',    false, false),
    ('eye_discharge',       'cattle',  false, false),
    ('swollen_head_face',   'poultry', true,  true),
    ('weight_loss',         'swine',   false, false),
    ('weight_loss',         'poultry', false, false),
    ('weight_loss',         'goat',    false, false),
    ('weight_loss',         'cattle',  false, false),
    ('abortion_stillbirth', 'swine',   true,  false),
    ('abortion_stillbirth', 'goat',    true,  false),
    ('abortion_stillbirth', 'cattle',  true,  false),
    ('skin_lesions',        'swine',   false, false),
    ('skin_lesions',        'poultry', false, false),
    ('skin_lesions',        'goat',    false, false),
    ('skin_lesions',        'cattle',  false, false),
    ('itching_scratching',  'swine',   false, false),
    ('itching_scratching',  'poultry', false, false),
    ('itching_scratching',  'goat',    false, false),
    ('itching_scratching',  'cattle',  false, false),
    ('blisters_mouth_feet', 'swine',   true,  true),
    ('blisters_mouth_feet', 'goat',    true,  true),
    ('blisters_mouth_feet', 'cattle',  true,  true),
    ('excessive_drooling',  'swine',   false, false),
    ('excessive_drooling',  'goat',    false, false),
    ('excessive_drooling',  'cattle',  false, false),
    ('swollen_udder',       'goat',    false, false),
    ('swollen_udder',       'cattle',  false, false),
    ('paralysis_twisted_neck','poultry', true, true),
    ('bloody_droppings',    'swine',   false, false),
    ('bloody_droppings',    'poultry', true,  false),
    ('bloody_droppings',    'goat',    false, false),
    ('bloody_droppings',    'cattle',  false, false),
    ('trembling_incoordination','swine',   false, false),
    ('trembling_incoordination','poultry', false, false),
    ('trembling_incoordination','goat',    true,  false),
    ('trembling_incoordination','cattle',  true,  false),
    ('ruffled_feathers',    'poultry', false, false),
    ('lumps_swelling',      'swine',   false, false),
    ('lumps_swelling',      'poultry', false, false),
    ('lumps_swelling',      'goat',    false, false),
    ('lumps_swelling',      'cattle',  false, false)
)
insert into public.symptom_species (symptom_id, species_id, is_serious, is_reportable)
select distinct on (sy.symptom_id, sp.species_id)
       sy.symptom_id, sp.species_id, p.is_serious, p.is_reportable
from pairs p
join public.symptom sy   on sy.name = p.symptom_name
join species_alias a     on a.species_key = p.species_key
join public.species sp   on lower(sp.species_name) = a.alias
order by sy.symptom_id, sp.species_id
on conflict (symptom_id, species_id) do nothing;

-- ---------------------------------------------------------------------
-- 3. vaccine (disease / vaccine names only; no brands, no doses)
--    species_key null = applies to more than one species
-- ---------------------------------------------------------------------
with species_alias (species_key, alias) as (
  values                              -- alias = lower(species.species_name)
    ('swine',   'swine'),
    ('poultry', 'chicken'),           -- poultry vaccines are tied to Chicken
    ('duck',    'duck'),
    ('goat',    'goat'),
    ('cattle',  'cattle')
),
v (name, name_filipino, species_key, description) as (
  values
    -- swine
    ('Hog cholera (CSF)'::text,                    'Hog cholera'::text,             'swine'::text,   null::text),
    ('Erysipelas',                                 'Erysipelas',                    'swine',         null),
    ('Parvovirus',                                 'Parvovirus',                    'swine',         'Breeding stock'),
    ('Porcine reproductive and respiratory syndrome (PRRS)', 'PRRS',                'swine',         null),
    ('Mycoplasma pneumonia',                       'Mycoplasma pneumonia',          'swine',         null),
    ('African swine fever (ASF)',                  'African swine fever (ASF)',     'swine',         'Record only if given under an official program. Confirm with BAI or your LGU'),
    -- poultry
    ('Newcastle disease',                          'Newcastle disease',             'poultry',       null),
    ('Infectious bursal disease (Gumboro)',        'Gumboro',                       'poultry',       null),
    ('Fowl pox',                                   'Fowl pox',                      'poultry',       null),
    ('Infectious bronchitis',                      'Infectious bronchitis',         'poultry',       null),
    ('Marek''s disease',                           'Marek''s disease',              'poultry',       null),
    ('Infectious coryza',                          'Infectious coryza',             'poultry',       null),
    ('Fowl cholera',                               'Fowl cholera',                  'poultry',       null),
    ('Avian influenza',                            'Avian influenza',               'poultry',       'Record only if given under an official program. Confirm with BAI or your LGU'),
    -- duck (SAMPLE: confirm with a vet)
    ('Duck plague (duck virus enteritis)',        'Duck plague',                   'duck',          null),
    -- cattle
    ('Hemorrhagic septicemia',                     'Hemorrhagic septicemia',        'cattle',        null),
    -- more than one species
    ('Foot-and-mouth disease',                     'Foot-and-mouth disease',        null,            null),
    ('Rabies',                                     'Rabies',                        null,            null),
    ('Clostridial (blackleg, enterotoxemia, tetanus)', 'Clostridial',               null,            'Mostly goats and cattle'),
    -- fallback so offline entry is never blocked
    ('Other / not listed',                         'Iba pa / wala sa listahan',     null,            'Use remarks to describe the vaccine')
)
insert into public.vaccine (name, name_filipino, species_id, description)
select v.name,
       v.name_filipino,
       (select sp.species_id
          from public.species sp
          join species_alias a on lower(sp.species_name) = a.alias
         where a.species_key = v.species_key
         limit 1),
       v.description
from v
on conflict (name) do nothing;

-- ---------------------------------------------------------------------
-- 4. medicine (generic names only; check the product label for dose and
--    withdrawal period; default_withdrawal_days left null on purpose)
-- ---------------------------------------------------------------------
insert into public.medicine (name, name_filipino, default_withdrawal_days, description)
values
  -- generic categories
  ('Dewormer (generic)',                 'Pang-deworm',                null, 'Check the product label for dose and withdrawal period'),
  ('Antibiotic (generic)',               'Antibiotic',                 null, 'Check the product label for dose and withdrawal period'),
  ('Vitamins / electrolytes (generic)',  'Bitamina / electrolytes',    null, null),
  ('Wound care (generic)',               'Panggamot sa sugat',         null, null),
  -- dewormers
  ('Ivermectin',                         'Ivermectin',                 null, 'Dewormer. Check the product label'),
  ('Albendazole',                        'Albendazole',                null, 'Dewormer. Check the product label'),
  ('Fenbendazole',                       'Fenbendazole',               null, 'Dewormer. Check the product label'),
  ('Levamisole',                         'Levamisole',                 null, 'Dewormer. Check the product label'),
  -- antibiotics
  ('Oxytetracycline',                    'Oxytetracycline',            null, 'Antibiotic. Check the product label'),
  ('Penicillin-streptomycin',            'Penicillin-streptomycin',    null, 'Antibiotic. Check the product label'),
  ('Amoxicillin',                        'Amoxicillin',                null, 'Antibiotic. Check the product label'),
  ('Tylosin',                            'Tylosin',                    null, 'Antibiotic. Check the product label'),
  ('Sulfonamide',                        'Sulfonamide',                null, 'Antibiotic. Check the product label'),
  -- other treatment groups
  ('Anticoccidial (generic)',            'Gamot sa coccidiosis',       null, 'Mostly poultry. Check the product label'),
  ('Anti-mange / anti-lice (generic)',   'Gamot sa kulap at kuto',     null, 'External parasites. Check the product label'),
  ('Anti-inflammatory / pain relief (generic)', 'Pampawala ng sakit at pamamaga', null, 'Check the product label'),
  ('Vitamin ADE',                        'Vitamin ADE',                null, null),
  ('Vitamin B-complex',                  'Vitamin B-complex',          null, null),
  ('Electrolytes / oral rehydration',    'Electrolytes / oral rehydration', null, null),
  ('Iron supplement (piglets)',          'Iron para sa biik',          null, null),
  ('Iodine solution',                    'Iodine',                     null, 'Wound and navel care'),
  -- fallback so offline entry is never blocked
  ('Other / not listed',                 'Iba pa / wala sa listahan',  null, 'Use remarks to describe the product')
on conflict (name) do nothing;

-- ---------------------------------------------------------------------
-- Checks after running (uncomment to use)
-- ---------------------------------------------------------------------
-- select count(*) as symptoms         from public.symptom;
-- select count(*) as symptom_species  from public.symptom_species;   -- 0 = species names did not match
-- select count(*) as vaccines         from public.vaccine;
-- select count(*) as medicines        from public.medicine;
--
-- -- rows per species (spot a species that matched nothing):
-- select sp.species_name, count(*) as symptom_rows
-- from public.symptom_species ss
-- join public.species sp on sp.species_id = ss.species_id
-- group by sp.species_name order by sp.species_name;
--
-- -- vaccines whose species did not resolve (species_id null but meant to be species-specific):
-- select name from public.vaccine where species_id is null order by name;