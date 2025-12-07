import './style.css'
import {io} from "socket.io-client";
import {Chart, registerables} from "chart.js";
import 'chartjs-adapter-luxon';
import zoomPlugin from 'chartjs-plugin-zoom';

Chart.register(...registerables, zoomPlugin);

type DataPoint = {
    id: number;
    param_id: number;
    timestamp: string; // ISO 8601 datetime string
    raw_value: string;
    parsed_key?: string | null;
}

type Parameter = {
    id: number;
    name: string;
    mode: string;
    endpoint?: string | null;
    interval_ms?: number | null;
    json_config?: Record<string, string> | null;
    created_at?: string | null; // ISO 8601 datetime string
}
declare global {
    interface Window {
        parameters: Parameter[]
        charts: Charts
        exportChartPNG: (paramId: number) => void
        exportChartCSV: (paramId: number) => void
    }
}


async function getDatapoints(query: { param_id?: number, range?: number }) {
    const params = new URLSearchParams(query as Record<string, string>)
    const response = await fetch('/api/datapoints?' + params.toString())
    const data = await response.json()
    return data as DataPoint[]
}

type LineChart = Chart<'line', number[], Date>
type Charts = Map<number, LineChart>

type RangeSelectedValue = 'custom' | number
type RangeInputValue = number
type RangeState = { selectedValue: RangeSelectedValue, inputValue: RangeInputValue }
type RangeMap = Map<number, RangeState>

const rangeMap: RangeMap = new Map(window.parameters.map(param => {
    return [param.id, {
        selectedValue: 600,
        inputValue: 86400
    }]
}))

function getActualRange(paramId: number) {
    const rangeState = rangeMap.get(paramId)!
    return rangeState.selectedValue === 'custom' ? rangeState.inputValue : rangeState.selectedValue
}

const datasetParsedKeySymbol = Symbol('parsed-key')

window.addEventListener('DOMContentLoaded', async () => {
    const initialDatapoints = await getDatapoints({range: 600})
    const charts = createCharts(initialDatapoints, window.parameters)
    window.charts = charts

    const socket = io('/', {
        path: '/ws/data',
        // enable reconnection with exponential backoff
        reconnection: true,
        reconnectionAttempts: Infinity,
        reconnectionDelay: 1000, // initial delay 1s
        reconnectionDelayMax: 30000, // max delay 30s
        randomizationFactor: 0.5, // add some jitter
    });

    socket.on('connect', () => {
        console.log('connected');
    });

    socket.on('data_update', (data) => {
        // return;
        const datapoints = JSON.parse(data) as DataPoint[]
        const insertedLabelsCache = new Set<string>()
        for (const datapoint of datapoints) {
            const param = window.parameters.find(p => p.id === datapoint.param_id)!
            const chart = charts.get(datapoint.param_id)
            // console.log('new!', datapoint.param_id);
            if (!chart) continue
            rangeMap.get(datapoint.param_id)!.inputValue
            const range = getActualRange(datapoint.param_id)

            const lowerBound = Number(new Date(datapoint.timestamp)) - range * 1000 // milliseconds
            const lastIncludedIndex = chart.data.labels!.findIndex(p => Number(p) >= lowerBound)

            if (param.json_config) {
                // @ts-ignore
                console.log('shift', param.id, datapoint.parsed_key, lastIncludedIndex)
                if (lastIncludedIndex > 0) {
                    for (let i = 0; i < lastIncludedIndex; i++)
                        chart.data.labels!.shift()
                    chart.data.datasets.forEach(dataset => {
                        for (let i = 0; i < lastIncludedIndex; i++)
                            dataset.data.shift()
                    })
                }
                const insertedLabelKey = `${datapoint.param_id}_${datapoint.timestamp}`
                if (!insertedLabelsCache.has(insertedLabelKey)) {
                    chart.data.labels!.push(new Date(datapoint.timestamp))
                    insertedLabelsCache.add(insertedLabelKey)
                }
                const dataset = chart.data.datasets.find(ds => ds[datasetParsedKeySymbol] === datapoint.parsed_key)
                if (!dataset) return console.warn('Dataset not found by parsed key', datapoint.parsed_key)
                dataset.data.push(Number(datapoint.raw_value))
            } else {
                if (lastIncludedIndex > 0) {
                    for (let i = 0; i < lastIncludedIndex; i++)
                        chart.data.labels!.shift()
                    for (let i = 0; i < lastIncludedIndex; i++)
                        chart.data.datasets[0].data.shift()
                }
                chart.data.labels!.push(new Date(datapoint.timestamp))
                chart.data.datasets[0].data.push(Number(datapoint.raw_value))
            }
            chart.update()
        }
    });

    socket.on('disconnect', () => {
        console.log('disconnected');
    });

    // @ts-ignore
    window.handleRangeSelectChange = handleRangeSelectChange

    function handleRangeSelectChange(this: HTMLSelectElement, paramId: number) {
        const rangeState = rangeMap.get(paramId)!
        if (this.value === 'custom') {
            rangeState.selectedValue = 'custom'
        } else {
            rangeState.selectedValue = parseInt(this.value)
        }
        handleRangeChange(paramId)
    }

    // @ts-ignore
    window.handleRangeInputChange = handleRangeInputChange

    function handleRangeInputChange(this: HTMLInputElement, paramId: number) {
        const rangeState = rangeMap.get(paramId)!
        rangeState.inputValue = parseInt(this.value)
        if (rangeState.selectedValue === 'custom')
            handleRangeChange(paramId)
    }

    async function handleRangeChange(paramId: number) {
        const chart = charts.get(paramId)
        if (!chart) return console.warn('Chart not found')

        const range = getActualRange(paramId)
        const datapoints = await getDatapoints({param_id: paramId, range})
        const param = window.parameters.find(p => p.id === paramId)!
        const {labels, datasets} = setupDataPoints(param, datapoints)
        chart.data.labels = labels
        chart.data.datasets = datasets
        chart.update()
    }

    function escapeCsv(val: string) {
        if (val === null || val === undefined) return ''
        const s = String(val)
        if (s.includes('"') || s.includes(',') || s.includes('\n') || s.includes('\r')) {
            return '"' + s.replace(/\"/g, '""') + '"'
        }
        return s
    }

    function exportChartPNG(paramId: number) {
        const chart = charts.get(paramId)
        if (!chart) return console.warn('Chart not found')
        const param = window.parameters.find(p => p.id === paramId)
        // Chart.js instance helper
        // @ts-ignore
        const dataUrl = (chart as any).toBase64Image ? (chart as any).toBase64Image() : (document.getElementById(`chart-${paramId}`) as HTMLCanvasElement).toDataURL('image/png')
        const link = document.createElement('a')
        link.href = dataUrl
        const safeName = (param && param.name) ? param.name : `chart-${paramId}`
        link.download = `${safeName}.png`
        document.body.appendChild(link)
        link.click()
        link.remove()
    }

    function exportChartCSV(paramId: number) {
        const chart = charts.get(paramId)
        if (!chart) return console.warn('Chart not found')
        const param = window.parameters.find(p => p.id === paramId)
        const labels = chart.data.labels || []
        const datasets = chart.data.datasets || []
        const rows: string[] = []
        if (param && param.json_config) {
            // Use the order from param.json_config keys and labels
            const keys = Object.keys(param.json_config)
            const header = ['timestamp', ...keys]
            rows.push(header.join(','))

            // Build a map key -> dataset for quick lookup
            const datasetByKey: Record<string, any> = {}
            for (const ds of datasets) {
                // @ts-ignore
                const parsedKey = ds[datasetParsedKeySymbol]
                if (parsedKey) datasetByKey[parsedKey] = ds
            }

            for (let i = 0; i < labels.length; i++) {
                const rawLabel = labels[i]
                const ts = rawLabel instanceof Date ? rawLabel.toISOString() : String(rawLabel)
                const values = keys.map(k => {
                    const ds = datasetByKey[k]
                    const v = ds ? (ds.data as any[])[i] : undefined
                    return escapeCsv(v === undefined || v === null ? '' : String(v))
                })
                rows.push([escapeCsv(ts), ...values].join(','))
            }
        } else {
            const header = ['timestamp', ...datasets.map(ds => ds.label || 'series')]
            rows.push(header.join(','))
            for (let i = 0; i < labels.length; i++) {
                const rawLabel = labels[i]
                const ts = rawLabel instanceof Date ? rawLabel.toISOString() : String(rawLabel)
                const values = datasets.map(ds => {
                    const v = (ds.data as any[])[i]
                    return escapeCsv(v === undefined || v === null ? '' : String(v))
                })
                rows.push([escapeCsv(ts), ...values].join(','))
            }
        }
        const csv = rows.join('\r\n')
        const blob = new Blob([csv], {type: 'text/csv;charset=utf-8;'})
        const url = URL.createObjectURL(blob)
        const link = document.createElement('a')
        link.href = url
        const safeName = (param && param.name) ? param.name : `chart-${paramId}`
        link.download = `${safeName}.csv`
        document.body.appendChild(link)
        link.click()
        link.remove()
        URL.revokeObjectURL(url)
    }

    // @ts-ignore
    window.exportChartPNG = exportChartPNG
    // @ts-ignore
    window.exportChartCSV = exportChartCSV
})

function createCharts(initialDatapoints: DataPoint[], parameters: Parameter[]): Charts {
    const charts = new Map<number, LineChart>()

    const datapointsByParamId = new Map<number, DataPoint[]>(parameters.map(p => [p.id, []]))
    for (const datapoint of initialDatapoints) {
        datapointsByParamId.get(datapoint.param_id)!.push(datapoint)
    }
    for (const param of window.parameters) {
        const chart = createChart(param, datapointsByParamId.get(param.id)!)
        charts.set(param.id, chart)
    }

    return charts
}

function createChart(param: Parameter, datapoints: DataPoint[]): LineChart {
    const ctx = (document.getElementById(`chart-${param.id}`) as HTMLCanvasElement).getContext('2d')!;
    const {labels, datasets} = setupDataPoints(param, datapoints);
    return new Chart(ctx, {
        type: 'line',
        data: {
            labels,
            datasets,
        },
        options: {
            responsive: true,
            scales: {
                x: {
                    type: 'time', // для оси X — временные метки
                    title: {
                        display: true,
                        text: 'Дата и время'
                    }
                },
                y: {
                    // beginAtZero: true,
                    title: {
                        display: true,
                        text: 'Значение'
                    }
                }
            },
            plugins: {
                legend: {
                    display: true,
                    position: 'top'
                },
                zoom: {
                    zoom: {
                        wheel: {
                            enabled: true,
                        },
                        pinch: {
                            enabled: true
                        },
                        mode: 'x',
                    }
                }
            },
        }
    });
}


function setupDataPoints(param: Parameter, datapoints: DataPoint[]) {
    if (!param.json_config) {
        return {
            labels: datapoints.map(p => new Date(p.timestamp)),
            datasets: [{
                label: param.name,
                data: datapoints.map(p => Number(p.raw_value)),
                fill: false,
                tension: 0.1
            }]
        }
    }

    const jsonDatapoints = {} as Record<string, number[]>
    for (const key in param.json_config)
        jsonDatapoints[key] = []

    for (const datapoint of datapoints) {
        const key = datapoint.parsed_key!
        jsonDatapoints[key]?.push(Number(datapoint.raw_value))
    }

    return {
        labels: Array.from(new Set(datapoints.map(p => p.timestamp))).map(p => new Date(p)),
        datasets: Object.entries(param.json_config).map(([key, label]) => ({
            [datasetParsedKeySymbol]: key,
            label: param.name + ': ' + label,
            data: jsonDatapoints[key]!,
            fill: false,
            tension: 0.1
        }))
    }
}