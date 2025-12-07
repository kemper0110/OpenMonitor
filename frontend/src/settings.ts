import toastr from './toastr';

document.addEventListener('DOMContentLoaded', () => {
    hydrateModeRadios()
    hydrateCreated()
    hydrateJson()
});

window.copyEndpoint = copyEndpoint
function copyEndpoint(endpoint: string) {
    navigator.clipboard.writeText(endpoint).then(() => {
        toastr.success('Endpoint copied!');
    }).catch(() => {
        prompt('Copy Endpoint:', endpoint);
    });
}

window.submitCreateParameterForm = submitCreateParameterForm

async function submitCreateParameterForm() {
    const form = document.getElementById('create-parameter-form') as HTMLFormElement
    const formData = new FormData(form)

    const jsonKeys = formData.getAll('json_keys[]') as string[];
    const jsonLabels = formData.getAll('json_labels[]') as string[];
    if (jsonKeys.length > 0) {
        const jsonConfig = Object.fromEntries(
            jsonKeys.map((key, i) => [key, jsonLabels[i]])
        )
        formData.append('json_config', JSON.stringify(jsonConfig))
    }
    formData.delete('json_keys[]')
    formData.delete('json_labels[]')


    const res = await fetch('/api/parameters', {
        method: 'POST',
        body: formData
    })
    if (res.status >= 200 && res.status < 300) {
        toastr.success('Parameter created!');
        window.location.reload();
    } else {
        toastr.error('Error creating parameter');
    }
}

window.deleteParam = (btn: HTMLButtonElement) => deleteParam(btn)

async function deleteParam(btn: HTMLButtonElement) {
    const id = btn.dataset.id!;
    const res = await fetch(`/api/parameters/${id}`, {
        method: 'DELETE'
    })
    if (res.status >= 200 && res.status < 300) {
        document.getElementById(`param-${id}`)?.remove();
    } else {
        toastr.error('Error deleting parameter');
    }
}

function hydrateCreated() {
    const btn = document.getElementById('created-copy-url')
    if (btn) {
        btn.addEventListener('click', () => {
            const url = btn.dataset.url!;
            navigator.clipboard.writeText(url).catch(() => {
                prompt('Copy URL:', url);
            });
        });
    }
}

function hydrateModeRadios() {
    const modeRadios = document.querySelectorAll('input[name="mode"]');
    const pollFieldsTemplate = document.getElementById('poll-fields-template') as HTMLTemplateElement;
    const pollFieldsContainer = document.getElementById('poll-fields') as HTMLDivElement;
    modeRadios.forEach(radio => {
        (radio as HTMLInputElement).addEventListener('change', () => {
            const radioValue = (radio as HTMLInputElement).value;
            if (radioValue === 'poll') {
                const fields = document.importNode(pollFieldsTemplate.content, true);
                pollFieldsContainer.appendChild(fields);
            } else {
                pollFieldsContainer.replaceChildren()
            }
        });
    });
}

function hydrateJson() {
    // JSON
    const jsonEnabled = document.getElementById('json_enabled') as HTMLInputElement;
    const jsonPairsSection = document.getElementById('json-pairs') as HTMLDivElement;
    const jsonPairsContainer = document.getElementById('json-pairs-container') as HTMLDivElement;
    // Переключение JSON
    jsonEnabled.addEventListener('change', () => {
        jsonPairsSection.classList.toggle('hidden', !jsonEnabled.checked);
        if (jsonEnabled.checked) {
            pushPair()
        } else {
            jsonPairsContainer.replaceChildren()
        }
    });


    const template = document.getElementById('json-pair-template')! as HTMLTemplateElement

    function pushPair() {
        jsonPairsContainer.appendChild(document.importNode(template.content, true));
    }

    // Добавление пары
    const addPairBtn = document.getElementById('add-pair');
    if (addPairBtn) {
        addPairBtn.addEventListener('click', pushPair);
    }
}