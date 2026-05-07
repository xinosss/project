function singleLineChart(id, data, label, yTitle){
  lineChart(id, data, 'year', [{key:'value', label, color:'#2a6f97'}], 'Год', yTitle || label);
}

function lineChart(id, data, xKey, series, xTitle='Год', yTitle='Значение', chartOptions={}){
  const ctx = document.getElementById(id);
  if(!ctx) return;

  const originalData = data || [];
  const buildChartData = (startYear = null) => {
    const viewData = startYear === null
      ? originalData
      : originalData.filter(d => Number(d[xKey]) >= startYear);

    return {
      labels: viewData.map(d => d[xKey]),
      datasets: series.map(s => ({
        label: s.label,
        data: viewData.map(d => d[s.key]),
        borderColor: s.color,
        tension: 0.2,
        _seriesKey: s.key
      }))
    };
  };

  const chart = new Chart(ctx, {
    type: 'line',
    data: buildChartData(),
    options: {
      plugins: {
        legend: {
          onClick: function(e, legendItem, legend){
            Chart.defaults.plugins.legend.onClick.call(this, e, legendItem, legend);
            applyVisibleRange();
          }
        }
      },
      scales: {
        x: {title: {display: true, text: xTitle}},
        y: {title: {display: true, text: yTitle}}
      }
    }
  });

  function applyVisibleRange(){
    const visibleDatasets = chart.data.datasets.filter((_, index) => chart.isDatasetVisible(index));
    let startYear = null;

    if(visibleDatasets.length === 1 && chartOptions.onlyVisibleStartYears){
      const seriesKey = visibleDatasets[0]._seriesKey;
      if(chartOptions.onlyVisibleStartYears[seriesKey]){
        startYear = chartOptions.onlyVisibleStartYears[seriesKey];
      }
    }

    const nextData = buildChartData(startYear);
    chart.data.labels = nextData.labels;
    chart.data.datasets.forEach((dataset, index) => {
      dataset.data = nextData.datasets[index].data;
    });
    chart.update();
  }
}

function barChart(id,data,labelKey,valKey,title,yTitle='Значение'){
  const ctx=document.getElementById(id);
  if(!ctx)return;
  new Chart(ctx,{type:'bar',data:{labels:data.map(d=>d[labelKey]),datasets:[{label:title,data:data.map(d=>d[valKey]),backgroundColor:'#52b788'}]},options:{scales:{x:{title:{display:true,text:'Районы'}},y:{title:{display:true,text:yTitle}}}}})
}

function scatterWithTrend(id, points, line, xTitle='Фактор (X)', yTitle='Урожайность (Y)'){
  const ctx=document.getElementById(id);
  if(!ctx)return;
  new Chart(ctx,{type:'scatter',data:{datasets:[{label:'Наблюдения',data:points,backgroundColor:'#2a6f97'},{label:'Линия тренда',data:line,type:'line',borderColor:'#ef476f',pointRadius:0}]},options:{scales:{x:{title:{display:true,text:xTitle}},y:{title:{display:true,text:yTitle}}}}})
}


function renderReportChart(id, config){
  if(!config) return;
  if(config.type === 'bar'){
    barChart(id, config.data || [], 'label', 'value', config.title || 'Диаграмма отчета', config.y_title || 'Значение');
  } else {
    singleLineChart(id, config.data || [], config.title || 'Динамика показателя', config.y_title || 'Значение');
  }
}
