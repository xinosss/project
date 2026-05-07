from math import sqrt
from db.connection import fetch_all, fetch_one


SOWN_CROP_NAMES = [
    'Однолетние травы',
    'Многолетние беспокровные травы посева текущего года',
]


def add_dynamic_metrics(series):
    prev = None
    for row in series:
        value = float(row['value']) if row['value'] is not None else 0.0
        if prev is None or prev == 0:
            row['abs_change'] = None
            row['growth_rate'] = None
        else:
            row['abs_change'] = value - prev
            row['growth_rate'] = (value / prev) * 100
        prev = value
    return series


def summarize_series(series, value_label='показатель'):
    if not series:
        return {'text': 'Нет данных для формирования аналитического вывода.'}
    clean = [r for r in series if r.get('value') is not None]
    if not clean:
        return {'text': 'Нет числовых значений для формирования аналитического вывода.'}
    first, last = clean[0], clean[-1]
    max_row = max(clean, key=lambda r: float(r['value']))
    min_row = min(clean, key=lambda r: float(r['value']))
    first_value = float(first['value'])
    last_value = float(last['value'])
    change = last_value - first_value
    growth = (last_value / first_value * 100) if first_value else None
    trend_word = 'увеличился' if change > 0 else 'снизился' if change < 0 else 'не изменился'
    return {
        'text': f'За период с {first["year"]} по {last["year"]} показатель {value_label} {trend_word} на {abs(change):.2f}. Максимальное значение наблюдалось в {max_row["year"]} году ({float(max_row["value"]):.2f}), минимальное — в {min_row["year"]} году ({float(min_row["value"]):.2f}).',
        'growth': growth,
        'change': change,
        'max_year': max_row['year'],
        'min_year': min_row['year'],
    }


def summarize_rating(rows, value_label='показателю'):
    if not rows:
        return 'Нет данных для формирования рейтингового вывода.'
    top = rows[0]
    bottom = rows[-1]
    diff = float(top['value']) - float(bottom['value'])
    return f'Лидером по {value_label} является {top["district_name"]} ({float(top["value"]):.2f}). Минимальное значение — у района {bottom["district_name"]} ({float(bottom["value"]):.2f}). Разница между максимумом и минимумом составляет {diff:.2f}.'


def interpret_correlation(r):
    if r is None:
        return 'Недостаточно данных для интерпретации связи.'
    abs_r = abs(float(r))
    if abs_r < 0.3:
        strength = 'слабая'
    elif abs_r < 0.7:
        strength = 'умеренная'
    else:
        strength = 'сильная'
    direction = 'положительная' if r > 0 else 'отрицательная' if r < 0 else 'отсутствует'
    return f'Связь является {strength} {direction}.'


def get_filters_data():
    districts = fetch_all('SELECT district_id, district_name FROM districts ORDER BY district_name;')
    crops = fetch_all(
        """
        SELECT fc.crop_id, fc.crop_name, fc.crop_group
        FROM feed_crops fc
        WHERE EXISTS (SELECT 1 FROM crop_yield cy WHERE cy.crop_id = fc.crop_id)
        ORDER BY fc.crop_name;
        """
    )
    years = fetch_all(
        """
        SELECT DISTINCT year FROM (
            SELECT year FROM sown_areas
            UNION SELECT year FROM crop_yield
            UNION SELECT year FROM mineral_fertilizers
            UNION SELECT year FROM air_temperature
            UNION SELECT year FROM plant_production_index
        ) y ORDER BY year;
        """
    )
    return {'districts': districts, 'crops': crops, 'years': years}


def _pct_change(current, previous):
    if previous in (None, 0):
        return None
    return (float(current) - float(previous)) / float(previous) * 100


def format_change(current, previous, unit=''):
    if current is None or previous in (None, 0):
        return 'нет данных для сравнения'
    change = float(current) - float(previous)
    pct = _pct_change(current, previous)
    direction = 'выше' if change > 0 else 'ниже' if change < 0 else 'без изменений относительно'
    unit_text = f' {unit}' if unit else ''
    if pct is None:
        return f'{direction} предыдущего года на {abs(change):.2f}{unit_text}'
    return f'{direction} предыдущего года на {abs(change):.2f}{unit_text} ({abs(pct):.1f}%)'


def get_dashboard_kpi():
    years = fetch_all("""
        SELECT DISTINCT year FROM (
            SELECT year FROM sown_areas
            UNION SELECT year FROM crop_yield
            UNION SELECT year FROM mineral_fertilizers
            UNION SELECT year FROM air_temperature
            UNION SELECT year FROM plant_production_index
        ) t ORDER BY year DESC LIMIT 2;
    """)
    latest_year = years[0]['year'] if years else None
    previous_year = years[1]['year'] if len(years) > 1 else None

    def values_for(year):
        if not year:
            return {'total_area': 0, 'total_fertilizers': 0, 'avg_temperature': 0, 'weighted_avg_yield': 0, 'plant_index': 0}
        return fetch_one(
            """
            WITH area_by_d AS (
                SELECT district_id, SUM(area_hectares) AS area_sum
                FROM sown_areas WHERE year = %s GROUP BY district_id
            ),
            yield_by_d AS (
                SELECT district_id, AVG(yield_value) AS yield_avg
                FROM crop_yield WHERE year = %s GROUP BY district_id
            )
            SELECT
                COALESCE((SELECT SUM(area_hectares) FROM sown_areas WHERE year = %s), 0) AS total_area,
                COALESCE((SELECT SUM(amount_centner) FROM mineral_fertilizers WHERE year = %s), 0) AS total_fertilizers,
                COALESCE((SELECT AVG(avg_temperature) FROM air_temperature WHERE year = %s), 0) AS avg_temperature,
                COALESCE((SELECT AVG(index_value) FROM plant_production_index WHERE year = %s), 0) AS plant_index,
                COALESCE((SELECT SUM(y.yield_avg * a.area_sum) / NULLIF(SUM(a.area_sum), 0)
                          FROM area_by_d a LEFT JOIN yield_by_d y ON y.district_id = a.district_id), 0) AS weighted_avg_yield;
            """,
            [year, year, year, year, year, year]
        )

    current = values_for(latest_year)
    previous = values_for(previous_year)
    return {
        **current,
        'latest_year': latest_year,
        'previous_year': previous_year,
        'cards': [
            {'title': 'Суммарная посевная площадь кормовых культур', 'value': current['total_area'], 'unit': 'га', 'change': format_change(current['total_area'], previous['total_area'], 'га')},
            {'title': 'Средняя урожайность кормовых культур', 'value': current['weighted_avg_yield'], 'unit': 'ц/га', 'change': format_change(current['weighted_avg_yield'], previous['weighted_avg_yield'], 'ц/га')},
            {'title': 'Объем внесения минеральных удобрений', 'value': current['total_fertilizers'], 'unit': 'ц', 'change': format_change(current['total_fertilizers'], previous['total_fertilizers'], 'ц')},
            {'title': 'Средняя температура воздуха', 'value': current['avg_temperature'], 'unit': '°C', 'change': format_change(current['avg_temperature'], previous['avg_temperature'], '°C')},
            {'title': 'Индекс производства продукции растениеводства', 'value': current['plant_index'], 'unit': '%', 'change': format_change(current['plant_index'], previous['plant_index'], 'п.п.')},
        ]
    }

def get_overview_trends():
    return fetch_all(
        """
        WITH area_by_dy AS (
            SELECT district_id, year, SUM(area_hectares) AS area_sum
            FROM sown_areas
            GROUP BY district_id, year
        ),
        yield_by_dy AS (
            SELECT district_id, year, AVG(yield_value) AS yield_avg
            FROM crop_yield
            GROUP BY district_id, year
        )
        SELECT
            a.year,
            SUM(a.area_sum) AS total_area,
            COALESCE(SUM(y.yield_avg * a.area_sum) / NULLIF(SUM(a.area_sum), 0), 0) AS weighted_yield
        FROM area_by_dy a
        LEFT JOIN yield_by_dy y ON y.district_id = a.district_id AND y.year = a.year
        GROUP BY a.year
        ORDER BY a.year;
        """
    )


def build_where(filters, crop_allowed=True):
    clauses, params = [], []
    if filters.get('district_id'):
        clauses.append('district_id = %s')
        params.append(filters['district_id'])
    if crop_allowed and filters.get('crop_id'):
        clauses.append('crop_id = %s')
        params.append(filters['crop_id'])
    if filters.get('year_from'):
        clauses.append('year >= %s')
        params.append(filters['year_from'])
    if filters.get('year_to'):
        clauses.append('year <= %s')
        params.append(filters['year_to'])
    return ('WHERE ' + ' AND '.join(clauses)) if clauses else '', params


def get_sown_areas(filters):
    clauses, params = [], []
    if filters.get('district_id'):
        clauses.append('sa.district_id = %s')
        params.append(filters['district_id'])
    if filters.get('crop_id'):
        clauses.append('sa.crop_id = %s')
        params.append(filters['crop_id'])
    if filters.get('crop_name'):
        clauses.append('fc.crop_name = %s')
        params.append(filters['crop_name'])
    if filters.get('year_from'):
        clauses.append('sa.year >= %s')
        params.append(filters['year_from'])
    if filters.get('year_to'):
        clauses.append('sa.year <= %s')
        params.append(filters['year_to'])

    where_sa = ('WHERE ' + ' AND '.join(clauses)) if clauses else ''
    rows = fetch_all(f"""SELECT sa.year, d.district_name, fc.crop_name, sa.area_hectares
                       FROM sown_areas sa JOIN districts d ON d.district_id=sa.district_id
                       JOIN feed_crops fc ON fc.crop_id=sa.crop_id {where_sa}
                       ORDER BY sa.year, d.district_name, fc.crop_name;""", params)
    chart = fetch_all(f"""SELECT sa.year, SUM(sa.area_hectares) AS value
                        FROM sown_areas sa
                        JOIN feed_crops fc ON fc.crop_id=sa.crop_id {where_sa}
                        GROUP BY sa.year ORDER BY sa.year;""", params)
    chart = add_dynamic_metrics(chart)
    return rows, chart, summarize_series(chart, 'посевных площадей кормовых культур')


def get_yield_data(filters):
    clauses, params = [], []
    if filters.get('district_id'):
        clauses.append('cy.district_id = %s')
        params.append(filters['district_id'])
    if filters.get('crop_id'):
        clauses.append('cy.crop_id = %s')
        params.append(filters['crop_id'])
    if filters.get('crop_name'):
        clauses.append('fc.crop_name = %s')
        params.append(filters['crop_name'])
    if filters.get('year_from'):
        clauses.append('cy.year >= %s')
        params.append(filters['year_from'])
    if filters.get('year_to'):
        clauses.append('cy.year <= %s')
        params.append(filters['year_to'])

    where_cy = ('WHERE ' + ' AND '.join(clauses)) if clauses else ''
    rows = fetch_all(f"""SELECT cy.year, d.district_name, fc.crop_name, cy.yield_value
                       FROM crop_yield cy JOIN districts d ON d.district_id=cy.district_id
                       JOIN feed_crops fc ON fc.crop_id=cy.crop_id {where_cy}
                       ORDER BY cy.year, d.district_name, fc.crop_name;""", params)
    chart = fetch_all(f"""SELECT cy.year, AVG(cy.yield_value) AS value
                        FROM crop_yield cy
                        JOIN feed_crops fc ON fc.crop_id=cy.crop_id {where_cy}
                        GROUP BY cy.year ORDER BY cy.year;""", params)
    chart = add_dynamic_metrics(chart)
    return rows, chart, summarize_series(chart, 'урожайности кормовых культур')


def get_fertilizers(filters):
    where, params = build_where(filters, crop_allowed=False)
    where_mf = where.replace('district_id', 'mf.district_id').replace('year', 'mf.year')
    rows = fetch_all(f"""SELECT mf.year, d.district_name, mf.amount_centner
                       FROM mineral_fertilizers mf JOIN districts d ON d.district_id=mf.district_id {where_mf}
                       ORDER BY mf.year, d.district_name;""", params)
    chart = fetch_all(f"""SELECT mf.year, SUM(mf.amount_centner) AS value
                        FROM mineral_fertilizers mf {where_mf}
                        GROUP BY mf.year ORDER BY mf.year;""", params)
    chart = add_dynamic_metrics(chart)
    return rows, chart, summarize_series(chart, 'объема внесения минеральных удобрений')


def get_temperature(filters):
    where, params = build_where(filters, crop_allowed=False)
    where_at = where.replace('district_id', 'at.district_id').replace('year', 'at.year')
    rows = fetch_all(f"""SELECT at.year, d.district_name, at.avg_temperature
                       FROM air_temperature at JOIN districts d ON d.district_id=at.district_id {where_at}
                       ORDER BY at.year, d.district_name;""", params)
    chart = fetch_all(f"""SELECT at.year, AVG(at.avg_temperature) AS value
                        FROM air_temperature at {where_at}
                        GROUP BY at.year ORDER BY at.year;""", params)
    chart = add_dynamic_metrics(chart)
    return rows, chart, summarize_series(chart, 'средней температуры воздуха')


def get_plant_production_index(filters):
    where, params = build_where(filters, crop_allowed=False)
    where_ppi = where.replace('district_id', 'ppi.district_id').replace('year', 'ppi.year')
    rows = fetch_all(f"""SELECT ppi.year, d.district_name, ppi.index_value
                       FROM plant_production_index ppi JOIN districts d ON d.district_id=ppi.district_id {where_ppi}
                       ORDER BY ppi.year, d.district_name;""", params)
    chart = fetch_all(f"""SELECT ppi.year, AVG(ppi.index_value) AS value
                        FROM plant_production_index ppi {where_ppi}
                        GROUP BY ppi.year ORDER BY ppi.year;""", params)
    chart = add_dynamic_metrics(chart)
    return rows, chart, summarize_series(chart, 'индекса производства продукции растениеводства')


def get_ratings(year=None, crop_id=None, crop_name=None):
    y_clauses, y_params = [], []
    a_clauses, a_params = [], []
    f_clauses, f_params = [], []
    if year:
        y_clauses.append('cy.year = %s'); y_params.append(year)
        a_clauses.append('sa.year = %s'); a_params.append(year)
        f_clauses.append('mf.year = %s'); f_params.append(year)
    if crop_id:
        y_clauses.append('cy.crop_id = %s'); y_params.append(crop_id)
        a_clauses.append('sa.crop_id = %s'); a_params.append(crop_id)
    if crop_name:
        y_clauses.append('fc.crop_name = %s'); y_params.append(crop_name)
        a_clauses.append('fc.crop_name = %s'); a_params.append(crop_name)
    y_where = 'WHERE ' + ' AND '.join(y_clauses) if y_clauses else ''
    a_where = 'WHERE ' + ' AND '.join(a_clauses) if a_clauses else ''
    f_where = 'WHERE ' + ' AND '.join(f_clauses) if f_clauses else ''

    y = fetch_all(f"""
        WITH ranked AS (
            SELECT d.district_name, AVG(cy.yield_value) AS value
            FROM crop_yield cy JOIN districts d ON d.district_id=cy.district_id
            JOIN feed_crops fc ON fc.crop_id=cy.crop_id
            {y_where}
            GROUP BY d.district_name
        )
        SELECT district_name, value, AVG(value) OVER () AS region_avg, value - AVG(value) OVER () AS deviation
        FROM ranked ORDER BY value DESC;
    """, y_params)
    a = fetch_all(f"""
        WITH ranked AS (
            SELECT d.district_name, SUM(sa.area_hectares) AS value
            FROM sown_areas sa JOIN districts d ON d.district_id=sa.district_id
            JOIN feed_crops fc ON fc.crop_id=sa.crop_id
            {a_where}
            GROUP BY d.district_name
        )
        SELECT district_name, value, AVG(value) OVER () AS region_avg, value - AVG(value) OVER () AS deviation
        FROM ranked ORDER BY value DESC;
    """, a_params)
    f = fetch_all(f"""
        WITH ranked AS (
            SELECT d.district_name, SUM(mf.amount_centner) AS value
            FROM mineral_fertilizers mf JOIN districts d ON d.district_id=mf.district_id
            {f_where}
            GROUP BY d.district_name
        )
        SELECT district_name, value, AVG(value) OVER () AS region_avg, value - AVG(value) OVER () AS deviation
        FROM ranked ORDER BY value DESC;
    """, f_params)
    insights = {
        'yield': summarize_rating(y, 'урожайности'),
        'area': summarize_rating(a, 'посевной площади'),
        'fertilizers': summarize_rating(f, 'внесению удобрений'),
    }
    return y, a, f, insights


def calc_corr_reg(points):
    n = len(points)
    if n < 2:
        return {'r': None, 'a': None, 'b': None, 'line': [], 'interpretation': interpret_correlation(None)}
    xs = [float(p['x']) for p in points]
    ys = [float(p['y']) for p in points]
    x_avg, y_avg = sum(xs) / n, sum(ys) / n
    num = sum((x - x_avg) * (y - y_avg) for x, y in zip(xs, ys))
    den_x = sum((x - x_avg) ** 2 for x in xs)
    den_y = sum((y - y_avg) ** 2 for y in ys)
    if den_x == 0 or den_y == 0:
        return {'r': None, 'a': None, 'b': None, 'line': [], 'interpretation': interpret_correlation(None)}
    b = num / den_x
    a = y_avg - b * x_avg
    r = num / sqrt(den_x * den_y)
    return {'r': r, 'a': a, 'b': b, 'line': [{'x': min(xs), 'y': a + b * min(xs)}, {'x': max(xs), 'y': a + b * max(xs)}], 'interpretation': interpret_correlation(r)}


def get_correlation_data(district_id=None, mode='fertilizer'):
    district_filter = 'WHERE cy.district_id = %s' if district_id else ''
    params = [district_id] if district_id else []
    if mode == 'fertilizer':
        rows = fetch_all(f"""SELECT cy.year, AVG(mf.amount_centner) AS x, AVG(cy.yield_value) AS y
                            FROM crop_yield cy JOIN mineral_fertilizers mf ON mf.district_id=cy.district_id AND mf.year=cy.year
                            {district_filter} GROUP BY cy.year ORDER BY cy.year;""", params)
    else:
        rows = fetch_all(f"""SELECT cy.year, AVG(at.avg_temperature) AS x, AVG(cy.yield_value) AS y
                            FROM crop_yield cy JOIN air_temperature at ON at.district_id=cy.district_id AND at.year=cy.year
                            {district_filter} GROUP BY cy.year ORDER BY cy.year;""", params)
    return rows, calc_corr_reg(rows)


def build_report_chart(rows, base_chart, filters, value_key, y_title, aggregate='sum'):
    def add_value(target, key, value):
        if value is None:
            return
        current = target.setdefault(key, {'sum': 0.0, 'count': 0})
        current['sum'] += float(value)
        current['count'] += 1

    def finish(items):
        result = []
        for key, item in items.items():
            if item['count'] == 0:
                value = 0.0
            elif aggregate == 'avg':
                value = item['sum'] / item['count']
            else:
                value = item['sum']
            result.append({'label': key, 'value': value})
        return result

    years = sorted({r['year'] for r in rows if r.get('year') is not None})
    districts = sorted({r.get('district_name') for r in rows if r.get('district_name')})
    single_year = len(years) == 1

    if single_year and len(districts) > 1:
        grouped = {}
        for row in rows:
            add_value(grouped, row.get('district_name', ''), row.get(value_key))
        data = sorted(finish(grouped), key=lambda x: x['value'], reverse=True)
        return {
            'type': 'bar',
            'data': data,
            'title': f'{y_title} по районам за {years[0]} год',
            'x_title': 'Район',
            'y_title': y_title,
        }

    line_data = [{'year': r['year'], 'value': r['value']} for r in base_chart]
    return {
        'type': 'line',
        'data': line_data,
        'title': f'Динамика: {y_title}',
        'x_title': 'Год',
        'y_title': y_title,
    }



def _get_years_for_table(table_name):
    rows = fetch_all(f'SELECT DISTINCT year FROM {table_name} ORDER BY year DESC;')
    return [r['year'] for r in rows]


def get_problem_zones(year=None):
    if not year:
        row = fetch_one("""
            SELECT MAX(year) AS year FROM (
                SELECT year FROM crop_yield
                UNION SELECT year FROM sown_areas
                UNION SELECT year FROM mineral_fertilizers
            ) t;
        """)
        year = row['year'] if row else None
    years = fetch_all("""
        SELECT DISTINCT year FROM (
            SELECT year FROM crop_yield
            UNION SELECT year FROM sown_areas
            UNION SELECT year FROM mineral_fertilizers
        ) t ORDER BY year DESC;
    """)
    if not year:
        return [], [], None

    rows = fetch_all("""
        WITH y AS (
            SELECT d.district_id, d.district_name, AVG(cy.yield_value) AS yield_value
            FROM districts d LEFT JOIN crop_yield cy ON cy.district_id = d.district_id AND cy.year = %s
            GROUP BY d.district_id, d.district_name
        ),
        a AS (
            SELECT d.district_id, SUM(sa.area_hectares) AS area_value
            FROM districts d LEFT JOIN sown_areas sa ON sa.district_id = d.district_id AND sa.year = %s
            GROUP BY d.district_id
        ),
        f AS (
            SELECT d.district_id, SUM(mf.amount_centner) AS fert_value
            FROM districts d LEFT JOIN mineral_fertilizers mf ON mf.district_id = d.district_id AND mf.year = %s
            GROUP BY d.district_id
        ),
        prev_y AS (
            SELECT district_id, AVG(yield_value) AS prev_yield
            FROM crop_yield WHERE year = %s GROUP BY district_id
        ),
        prev_a AS (
            SELECT district_id, SUM(area_hectares) AS prev_area
            FROM sown_areas WHERE year = %s GROUP BY district_id
        ),
        combined AS (
            SELECT y.district_name, y.yield_value, a.area_value, f.fert_value, py.prev_yield, pa.prev_area,
                   AVG(y.yield_value) OVER () AS avg_yield,
                   AVG(a.area_value) OVER () AS avg_area,
                   AVG(f.fert_value) OVER () AS avg_fert
            FROM y
            LEFT JOIN a ON a.district_id = y.district_id
            LEFT JOIN f ON f.district_id = y.district_id
            LEFT JOIN prev_y py ON py.district_id = y.district_id
            LEFT JOIN prev_a pa ON pa.district_id = y.district_id
        )
        SELECT * FROM combined ORDER BY district_name;
    """, [year, year, year, year - 1, year - 1])

    def priority_by_deviation(value, reference):
        if reference in (None, 0):
            return None, None
        deviation = (float(reference) - float(value)) / float(reference) * 100
        if deviation >= 20:
            priority = 'Высокий'
        elif deviation >= 10:
            priority = 'Средний'
        else:
            priority = 'Низкий'
        return deviation, priority

    def add_problem(district, problem, value, reference, unit):
        deviation, priority = priority_by_deviation(value, reference)
        if deviation is None:
            return
        problems.append({
            'district_name': district,
            'problem': problem,
            'value': value,
            'reference': reference,
            'unit': unit,
            'deviation_percent': deviation,
            'priority': priority,
        })

    problems = []
    for r in rows:
        district = r['district_name']
        if r.get('yield_value') is not None and r.get('avg_yield') is not None and float(r['yield_value']) < float(r['avg_yield']):
            add_problem(district, 'Урожайность ниже среднего по области', r['yield_value'], r['avg_yield'], 'ц/га')
        if r.get('fert_value') is not None and r.get('avg_fert') is not None and float(r['fert_value']) < float(r['avg_fert']):
            add_problem(district, 'Внесение удобрений ниже среднего по области', r['fert_value'], r['avg_fert'], 'ц')
        if r.get('area_value') is not None and r.get('prev_area') not in (None, 0) and float(r['area_value']) < float(r['prev_area']):
            add_problem(district, 'Сокращение посевной площади к предыдущему году', r['area_value'], r['prev_area'], 'га')
        if r.get('yield_value') is not None and r.get('prev_yield') not in (None, 0) and float(r['yield_value']) < float(r['prev_yield']):
            add_problem(district, 'Снижение урожайности к предыдущему году', r['yield_value'], r['prev_yield'], 'ц/га')

    priority_order = {'Высокий': 0, 'Средний': 1, 'Низкий': 2}
    problems.sort(key=lambda p: (priority_order.get(p['priority'], 3), -p['deviation_percent'], p['district_name']))
    return problems, years, year


def get_top_bottom(metric='yield', year=None, crop_name=None):
    if not year:
        row = fetch_one("SELECT MAX(year) AS year FROM crop_yield;")
        year = row['year'] if row else None
    if metric == 'area':
        clauses, params = ['sa.year = %s'], [year]
        if crop_name:
            clauses.append('fc.crop_name = %s'); params.append(crop_name)
        where = 'WHERE ' + ' AND '.join(clauses)
        rows = fetch_all(f"""
            SELECT d.district_name, SUM(sa.area_hectares) AS value
            FROM sown_areas sa JOIN districts d ON d.district_id=sa.district_id
            JOIN feed_crops fc ON fc.crop_id=sa.crop_id
            {where}
            GROUP BY d.district_name ORDER BY value DESC;
        """, params)
        label = 'посевной площади кормовых культур, га'
    elif metric == 'fertilizers':
        rows = fetch_all("""
            SELECT d.district_name, SUM(mf.amount_centner) AS value
            FROM mineral_fertilizers mf JOIN districts d ON d.district_id=mf.district_id
            WHERE mf.year = %s
            GROUP BY d.district_name ORDER BY value DESC;
        """, [year])
        label = 'объему внесения минеральных удобрений, ц'
    else:
        clauses, params = ['cy.year = %s'], [year]
        if crop_name:
            clauses.append('fc.crop_name = %s'); params.append(crop_name)
        where = 'WHERE ' + ' AND '.join(clauses)
        rows = fetch_all(f"""
            SELECT d.district_name, AVG(cy.yield_value) AS value
            FROM crop_yield cy JOIN districts d ON d.district_id=cy.district_id
            JOIN feed_crops fc ON fc.crop_id=cy.crop_id
            {where}
            GROUP BY d.district_name ORDER BY value DESC;
        """, params)
        label = 'урожайности кормовых культур, ц/га'
    return {'rows': rows, 'top': rows[:5], 'bottom': list(reversed(rows[-5:])), 'label': label, 'year': year}


def get_yield_forecast(filters):
    points = [{'year': int(r['year']), 'value': float(r['value'])} for r in get_yield_data(filters)[1] if r.get('value') is not None and int(r['year']) >= 2012]
    if len(points) < 2:
        return {'points': points, 'forecast_year': None, 'forecast_value': None, 'a': None, 'b': None, 'chart': points, 'insight': 'Недостаточно данных для построения прогноза.'}
    xs = [p['year'] for p in points]
    ys = [p['value'] for p in points]
    n = len(points)
    x_avg, y_avg = sum(xs) / n, sum(ys) / n
    den = sum((x - x_avg) ** 2 for x in xs)
    b = sum((x - x_avg) * (y - y_avg) for x, y in zip(xs, ys)) / den if den else 0
    a = y_avg - b * x_avg
    forecast_year = max(xs) + 1
    forecast_value = a + b * forecast_year
    chart = [
        {
            'year': p['year'],
            'actual_value': p['value'],
            'trend_value': a + b * p['year'],
            'forecast_value': None,
        }
        for p in points
    ]
    chart.append({
        'year': forecast_year,
        'actual_value': None,
        'trend_value': forecast_value,
        'forecast_value': forecast_value,
    })
    direction = 'положительную' if b > 0 else 'отрицательную' if b < 0 else 'стабильную'
    insight = f'На основе линейного тренда урожайность кормовых культур имеет {direction} динамику. Прогнозное значение на {forecast_year} год составляет {forecast_value:.2f} ц/га.'
    return {'points': points, 'forecast_year': forecast_year, 'forecast_value': forecast_value, 'a': a, 'b': b, 'chart': chart, 'insight': insight}


def get_compare_districts(district_1=None, district_2=None, metric='yield', filters=None):
    filters = filters or {}
    districts = get_filters_data()['districts']
    if not district_1 and len(districts) > 0:
        district_1 = districts[0]['district_id']
    if not district_2 and len(districts) > 1:
        district_2 = districts[1]['district_id']

    def metric_query(alias, table, value_expr, joins='', crop=False, aggregate='AVG'):
        clauses = [f'{alias}.district_id IN (%s, %s)']
        params = [district_1, district_2]
        if filters.get('year_from'):
            clauses.append(f'{alias}.year >= %s'); params.append(filters['year_from'])
        if filters.get('year_to'):
            clauses.append(f'{alias}.year <= %s'); params.append(filters['year_to'])
        if crop and filters.get('crop_name'):
            clauses.append('fc.crop_name = %s'); params.append(filters['crop_name'])
        where = 'WHERE ' + ' AND '.join(clauses)
        return f"""
            SELECT {alias}.year, d.district_id, d.district_name, {aggregate}({value_expr}) AS value
            FROM {table} {alias} JOIN districts d ON d.district_id={alias}.district_id
            {joins}
            {where}
            GROUP BY {alias}.year, d.district_id, d.district_name
            ORDER BY {alias}.year, d.district_name;
        """, params

    if metric == 'area':
        sql, params = metric_query('sa', 'sown_areas', 'sa.area_hectares', 'JOIN feed_crops fc ON fc.crop_id=sa.crop_id', crop=True, aggregate='SUM')
        label, unit = 'Посевная площадь кормовых культур', 'га'
    elif metric == 'fertilizers':
        sql, params = metric_query('mf', 'mineral_fertilizers', 'mf.amount_centner', aggregate='SUM')
        label, unit = 'Объем внесения минеральных удобрений', 'ц'
    elif metric == 'temperature':
        sql, params = metric_query('at', 'air_temperature', 'at.avg_temperature')
        label, unit = 'Средняя температура воздуха', '°C'
    elif metric == 'index':
        sql, params = metric_query('ppi', 'plant_production_index', 'ppi.index_value')
        label, unit = 'Индекс производства продукции растениеводства', '%'
    else:
        sql, params = metric_query('cy', 'crop_yield', 'cy.yield_value', 'JOIN feed_crops fc ON fc.crop_id=cy.crop_id', crop=True)
        label, unit = 'Урожайность кормовых культур', 'ц/га'

    raw = fetch_all(sql, params)
    d1_name = next((d['district_name'] for d in districts if d['district_id'] == district_1), 'Район 1')
    d2_name = next((d['district_name'] for d in districts if d['district_id'] == district_2), 'Район 2')
    by_year = {}
    for r in raw:
        item = by_year.setdefault(r['year'], {'year': r['year'], 'district_1': None, 'district_2': None})
        if r['district_id'] == district_1:
            item['district_1'] = r['value']
        elif r['district_id'] == district_2:
            item['district_2'] = r['value']
    rows = []
    for year in sorted(by_year):
        item = by_year[year]
        v1, v2 = item['district_1'], item['district_2']
        diff = float(v1) - float(v2) if v1 is not None and v2 is not None else None
        rows.append({**item, 'difference': diff})
    if rows:
        last = rows[-1]
        if last['district_1'] is not None and last['district_2'] is not None:
            leader = d1_name if float(last['district_1']) >= float(last['district_2']) else d2_name
            insight = f'В последнем доступном году ({last["year"]}) более высокое значение показателя имеет {leader}. Разница между районами составляет {abs(float(last["difference"] or 0)):.2f} {unit}.'
        else:
            insight = 'Для последнего года недостаточно данных по одному из районов.'
    else:
        insight = 'Нет данных для сравнения выбранных районов.'
    return {'rows': rows, 'district_1': district_1, 'district_2': district_2, 'district_1_name': d1_name, 'district_2_name': d2_name, 'metric': metric, 'label': label, 'unit': unit, 'insight': insight}

def get_report_data(report_type, filters):
    if report_type == 'yield':
        rows, chart, insight = get_yield_data(filters)
        columns = [('year', 'Год'), ('district_name', 'Район'), ('crop_name', 'Кормовая культура'), ('yield_value', 'Урожайность кормовых культур, ц/га')]
        title = 'Отчет по урожайности кормовых культур'
        report_chart = build_report_chart(rows, chart, filters, 'yield_value', 'Урожайность кормовых культур, ц/га', aggregate='avg')
    elif report_type == 'fertilizers':
        rows, chart, insight = get_fertilizers(filters)
        columns = [('year', 'Год'), ('district_name', 'Район'), ('amount_centner', 'Объем внесения минеральных удобрений, ц')]
        title = 'Отчет по внесению минеральных удобрений'
        report_chart = build_report_chart(rows, chart, filters, 'amount_centner', 'Объем внесения минеральных удобрений, ц', aggregate='sum')
    elif report_type == 'temperature':
        rows, chart, insight = get_temperature(filters)
        columns = [('year', 'Год'), ('district_name', 'Район'), ('avg_temperature', 'Средняя температура воздуха, °C')]
        title = 'Отчет по температуре воздуха'
        report_chart = build_report_chart(rows, chart, filters, 'avg_temperature', 'Температура, °C', aggregate='avg')
    elif report_type == 'index':
        rows, chart, insight = get_plant_production_index(filters)
        columns = [('year', 'Год'), ('district_name', 'Район'), ('index_value', 'Индекс производства продукции растениеводства, %')]
        title = 'Отчет по индексу производства продукции растениеводства'
        report_chart = build_report_chart(rows, chart, filters, 'index_value', 'Индекс производства продукции растениеводства, %', aggregate='avg')
    else:
        rows, chart, insight = get_sown_areas(filters)
        columns = [('year', 'Год'), ('district_name', 'Район'), ('crop_name', 'Кормовая культура'), ('area_hectares', 'Посевная площадь кормовых культур, га')]
        title = 'Отчет по посевным площадям кормовых культур'
        report_chart = build_report_chart(rows, chart, filters, 'area_hectares', 'Посевная площадь кормовых культур, га', aggregate='sum')
    return {
        'title': title,
        'rows': rows,
        'chart': chart,
        'report_chart': report_chart,
        'insight': insight,
        'columns': columns,
        'type': report_type,
    }
