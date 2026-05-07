CREATE TABLE districts (district_id SERIAL PRIMARY KEY, district_name VARCHAR(120) NOT NULL);
CREATE TABLE feed_crops (crop_id SERIAL PRIMARY KEY, crop_name VARCHAR(120) NOT NULL, crop_group VARCHAR(120));
CREATE TABLE sown_areas (sown_area_id SERIAL PRIMARY KEY, district_id INT REFERENCES districts(district_id), crop_id INT REFERENCES feed_crops(crop_id), year INT NOT NULL, area_hectares NUMERIC(14,2) NOT NULL);
CREATE TABLE crop_yield (yield_id SERIAL PRIMARY KEY, district_id INT REFERENCES districts(district_id), crop_id INT REFERENCES feed_crops(crop_id), year INT NOT NULL, yield_value NUMERIC(10,2) NOT NULL);
CREATE TABLE mineral_fertilizers (fertilizer_id SERIAL PRIMARY KEY, district_id INT REFERENCES districts(district_id), year INT NOT NULL, amount_centner NUMERIC(14,2) NOT NULL);
CREATE TABLE air_temperature (temperature_id SERIAL PRIMARY KEY, district_id INT REFERENCES districts(district_id), year INT NOT NULL, avg_temperature NUMERIC(6,2) NOT NULL);
CREATE TABLE plant_production_index (index_id SERIAL PRIMARY KEY, district_id INT REFERENCES districts(district_id), year INT NOT NULL, index_value NUMERIC(10,2) NOT NULL);
