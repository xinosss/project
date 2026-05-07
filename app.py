from csv import writer
from datetime import datetime
from io import StringIO
from flask import Flask, Response, render_template, request
from services.analytics import (
    SOWN_CROP_NAMES,
    get_filters_data,
    get_dashboard_kpi,
    get_overview_trends,
    get_sown_areas,
    get_yield_data,
    get_fertilizers,
    get_temperature,
    get_plant_production_index,
    get_ratings,
    get_correlation_data,
    get_report_data,
    get_problem_zones,
    get_top_bottom,
    get_yield_forecast,
    get_compare_districts,
    summarize_series,
)

app = Flask(__name__)


def collect_filters():
    return {
        'district_id': request.args.get('district_id', type=int),
        'crop_id': request.args.get('crop_id', type=int),
        'crop_name': request.args.get('crop_name'),
        'year_from': request.args.get('year_from', type=int),
        'year_to': request.args.get('year_to', type=int),
    }


def build_crop_name_options(crops):
    names = []
    for crop in crops:
        name = crop.get('crop_name') if hasattr(crop, 'get') else crop['crop_name']
        if name not in names:
            names.append(name)
    for name in SOWN_CROP_NAMES:
        if name not in names:
            names.append(name)
    return names


def csv_response(filename, columns, rows):
    output = StringIO()
    output.write('\ufeff')
    csv_writer = writer(output, delimiter=';')
    csv_writer.writerow([title for _, title in columns])
    for row in rows:
        csv_writer.writerow([row.get(key, '') for key, _ in columns])
    return Response(
        output.getvalue(),
        mimetype='text/csv; charset=utf-8',
        headers={'Content-Disposition': f'attachment; filename={filename}'},
    )


@app.route('/')
def dashboard():
    filters_data = get_filters_data()
    trend = get_overview_trends()
    area_series = [{'year': r['year'], 'value': r['total_area']} for r in trend]
    yield_series = [{'year': r['year'], 'value': r['weighted_yield']} for r in trend if int(r['year']) >= 2012]
    return render_template(
        'dashboard.html',
        filters=filters_data,
        kpi=get_dashboard_kpi(),
        trend=trend,
        area_insight=summarize_series(area_series, 'посевных площадей кормовых культур'),
        yield_insight=summarize_series(yield_series, 'урожайности кормовых культур'),
        top_bottom=get_top_bottom('yield'),
    )


@app.route('/sown-areas')
def sown_areas():
    f = collect_filters()
    filters_data = get_filters_data()
    rows, chart, insight = get_sown_areas(f)
    return render_template('sown_areas.html', filters=filters_data, selected=f, rows=rows, chart=chart, insight=insight)


@app.route('/yield')
def yield_page():
    f = collect_filters()
    filters_data = get_filters_data()
    rows, chart, insight = get_yield_data(f)
    return render_template('yield.html', filters=filters_data, selected=f, rows=rows, chart=chart, insight=insight)


@app.route('/fertilizers')
def fertilizers():
    f = collect_filters()
    filters_data = get_filters_data()
    rows, chart, insight = get_fertilizers(f)
    return render_template('fertilizers.html', filters=filters_data, selected=f, rows=rows, chart=chart, insight=insight)


@app.route('/temperature')
def temperature():
    f = collect_filters()
    filters_data = get_filters_data()
    rows, chart, insight = get_temperature(f)
    return render_template('temperature.html', filters=filters_data, selected=f, rows=rows, chart=chart, insight=insight)


@app.route('/plant-index')
def plant_index():
    f = collect_filters()
    filters_data = get_filters_data()
    rows, chart, insight = get_plant_production_index(f)
    return render_template('plant_index.html', filters=filters_data, selected=f, rows=rows, chart=chart, insight=insight)


@app.route('/ratings')
def ratings():
    year = request.args.get('year', type=int)
    crop_id = request.args.get('crop_id', type=int)
    crop_name = request.args.get('crop_name')
    filters_data = get_filters_data()
    rating_crop_options = build_crop_name_options(filters_data['crops'])
    y, a, f, insights = get_ratings(year, crop_id, crop_name)
    return render_template(
        'ratings.html',
        filters=filters_data,
        rating_crop_options=rating_crop_options,
        selected_year=year,
        selected_crop=crop_id,
        selected_crop_name=crop_name,
        yield_rows=y,
        area_rows=a,
        fert_rows=f,
        insights=insights,
    )


@app.route('/problem-zones')
def problem_zones():
    year = request.args.get('year', type=int)
    selected_problem = request.args.get('problem_type', '')
    problems, years, selected_year = get_problem_zones(year)
    problem_types = list(dict.fromkeys(p['problem'] for p in problems))
    if selected_problem:
        problems = [p for p in problems if p['problem'] == selected_problem]
    return render_template(
        'problem_zones.html',
        problems=problems,
        years=years,
        selected_year=selected_year,
        problem_types=problem_types,
        selected_problem=selected_problem,
    )


@app.route('/forecast')
def forecast():
    f = collect_filters()
    filters_data = get_filters_data()
    forecast_data = get_yield_forecast(f)
    return render_template(
        'forecast.html',
        filters=filters_data,
        selected=f,
        forecast=forecast_data,
        crop_name_options=build_crop_name_options(filters_data['crops']),
    )


@app.route('/compare')
def compare():
    f = collect_filters()
    district_1 = request.args.get('district_1', type=int)
    district_2 = request.args.get('district_2', type=int)
    metric = request.args.get('metric', default='yield')
    filters_data = get_filters_data()
    comparison = get_compare_districts(district_1, district_2, metric, f)
    return render_template(
        'compare.html',
        filters=filters_data,
        selected=f,
        comparison=comparison,
        metric=metric,
        crop_name_options=build_crop_name_options(filters_data['crops']),
    )


@app.route('/correlation')
def correlation():
    district_id = request.args.get('district_id', type=int)
    mode = request.args.get('mode', default='fertilizer')
    filters_data = get_filters_data()
    points, stats = get_correlation_data(district_id, mode)
    return render_template('correlation.html', filters=filters_data, selected_district=district_id, mode=mode, points=points, stats=stats)


@app.route('/reports')
def reports():
    f = collect_filters()
    report_type = request.args.get('type', default='sown_areas')
    include_chart_values = request.args.getlist('include_chart')
    include_chart = True if not request.args else '1' in include_chart_values
    filters_data = get_filters_data()
    report = get_report_data(report_type, f)
    return render_template(
        'reports.html',
        filters=filters_data,
        selected=f,
        report=report,
        report_type=report_type,
        include_chart=include_chart,
        crop_name_options=build_crop_name_options(filters_data['crops']),
        generated_date=datetime.now().strftime('%d.%m.%Y'),
    )


@app.route('/export/<dataset>')
def export_data(dataset):
    f = collect_filters()
    mapping = {
        'sown_areas': lambda: get_report_data('sown_areas', f),
        'yield': lambda: get_report_data('yield', f),
        'fertilizers': lambda: get_report_data('fertilizers', f),
        'temperature': lambda: get_report_data('temperature', f),
        'index': lambda: get_report_data('index', f),
    }
    if dataset == 'ratings':
        year = request.args.get('year', type=int)
        crop_id = request.args.get('crop_id', type=int)
        crop_name = request.args.get('crop_name')
        yield_rows, area_rows, fert_rows, _ = get_ratings(year, crop_id, crop_name)
        columns = [('district_name', 'Район'), ('value', 'Значение'), ('region_avg', 'Среднее по области'), ('deviation', 'Отклонение')]
        rows = [{**r, 'district_name': 'Урожайность: ' + r['district_name']} for r in yield_rows]
        rows += [{**r, 'district_name': 'Площадь: ' + r['district_name']} for r in area_rows]
        rows += [{**r, 'district_name': 'Удобрения: ' + r['district_name']} for r in fert_rows]
        return csv_response('ratings.csv', columns, rows)
    if dataset == 'problem_zones':
        year = request.args.get('year', type=int)
        selected_problem = request.args.get('problem_type', '')
        problems, _, _ = get_problem_zones(year)
        if selected_problem:
            problems = [p for p in problems if p['problem'] == selected_problem]
        columns = [('district_name', 'Район'), ('problem', 'Проблема'), ('value', 'Значение'), ('reference', 'База сравнения'), ('unit', 'Единица измерения'), ('deviation_percent', 'Отклонение, %'), ('priority', 'Приоритет')]
        return csv_response('problem_zones.csv', columns, problems)
    if dataset == 'forecast':
        forecast = get_yield_forecast(f)
        columns = [('year', 'Год'), ('actual_value', 'Фактическая урожайность кормовых культур, ц/га'), ('trend_value', 'Значение по линии тренда, ц/га'), ('forecast_value', 'Прогноз урожайности кормовых культур, ц/га')]
        return csv_response('forecast.csv', columns, forecast.get('chart', []))
    if dataset == 'compare':
        district_1 = request.args.get('district_1', type=int)
        district_2 = request.args.get('district_2', type=int)
        metric = request.args.get('metric', default='yield')
        comparison = get_compare_districts(district_1, district_2, metric, f)
        rows = []
        for row in comparison['rows']:
            rows.append({
                'year': row.get('year'),
                'district_1_name': comparison['district_1_name'],
                'district_1': row.get('district_1'),
                'district_2_name': comparison['district_2_name'],
                'district_2': row.get('district_2'),
                'difference': row.get('difference'),
                'unit': comparison['unit'],
            })
        columns = [('year', 'Год'), ('district_1_name', 'Район 1'), ('district_1', 'Значение района 1'), ('district_2_name', 'Район 2'), ('district_2', 'Значение района 2'), ('difference', 'Разница'), ('unit', 'Единица измерения')]
        return csv_response('compare.csv', columns, rows)
    if dataset == 'correlation':
        district_id = request.args.get('district_id', type=int)
        mode = request.args.get('mode', default='fertilizer')
        points, stats = get_correlation_data(district_id, mode)
        factor_title = 'Объем внесения минеральных удобрений, ц' if mode == 'fertilizer' else 'Средняя температура воздуха, °C'
        rows = [dict(p) for p in points]
        if rows:
            rows[0]['r'] = stats.get('r')
            rows[0]['a'] = stats.get('a')
            rows[0]['b'] = stats.get('b')
            rows[0]['interpretation'] = stats.get('interpretation')
        columns = [('year', 'Год'), ('x', factor_title), ('y', 'Урожайность кормовых культур, ц/га'), ('r', 'Коэффициент корреляции'), ('a', 'Свободный член регрессии'), ('b', 'Коэффициент регрессии'), ('interpretation', 'Интерпретация взаимосвязи')]
        return csv_response('correlation.csv', columns, rows)
    report = mapping.get(dataset, mapping['sown_areas'])()
    return csv_response(f'{dataset}.csv', report['columns'], report['rows'])


if __name__ == '__main__':
    app.run(debug=True)
