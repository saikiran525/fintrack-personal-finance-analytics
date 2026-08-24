const colors = ['#205b4b','#e98e57','#9fc7ce','#f3c65e','#9bafa3','#cc5d43'];
document.querySelectorAll('.budget-row').forEach(row => {
	const amount = row.querySelector('.budget-title strong');
	const status = row.querySelector('.budget-status');
	const category = row.querySelector('.budget-title span')?.textContent.trim();
	const values = amount?.textContent.match(/[₹$][\d,.]+/g)?.map(value => Number(value.replace(/[^\d.]/g, '')));
	if (values?.length === 2 && values[0] >= values[1]) {
		status.textContent = `You purchased ₹${(values[0] - values[1]).toLocaleString(undefined, {minimumFractionDigits: 2})} more than your ${category} budget.`;
	}
});
const topActions = document.querySelector('.top-actions');
if (topActions && !document.querySelector('#quickAddTop')) {
	const quickAdd = document.createElement('button');
	quickAdd.id = 'quickAddTop';
	quickAdd.className = 'top-link';
	quickAdd.type = 'button';
	quickAdd.textContent = '+ Add today';
	quickAdd.onclick = () => { document.querySelector('.entry-form')?.scrollIntoView({behavior: 'smooth'}); document.querySelector('input[name="amount"]')?.focus(); };
	const importButton = document.createElement('button');
	importButton.className = 'top-link';
	importButton.type = 'button';
	importButton.textContent = '↑ Import';
	importButton.onclick = () => document.querySelector('.import-box')?.scrollIntoView({behavior: 'smooth'});
	topActions.prepend(importButton);
	topActions.prepend(quickAdd);
}
new Chart(document.querySelector('#trendChart'), {type:'line', data:{labels:trendData.map(item=>item.month), datasets:[{label:'Income',data:trendData.map(item=>item.income),borderColor:'#356b62',backgroundColor:'rgba(53,107,98,.08)',fill:true,tension:.35,pointRadius:2},{label:'Expenses',data:trendData.map(item=>item.expenses),borderColor:'#c86549',backgroundColor:'rgba(200,101,73,.06)',fill:true,tension:.35,pointRadius:2}]}, options:{responsive:true,maintainAspectRatio:false,plugins:{legend:{display:false}},scales:{y:{border:{display:false},grid:{color:'#eee7df'},ticks:{callback:value=>'₹'+Number(value).toLocaleString(),font:{size:10},color:'#87928b'}},x:{border:{display:false},grid:{display:false},ticks:{font:{size:10},color:'#87928b'}}}}});
new Chart(document.querySelector('#categoryChart'), {type:'doughnut',data:{labels:categoryData.map(item=>item.category),datasets:[{data:categoryData.map(item=>item.amount),backgroundColor:colors,borderColor:'#fff',borderWidth:3}]},options:{responsive:true,maintainAspectRatio:false,cutout:'72%',plugins:{legend:{display:false}}}});

const moodButton = document.querySelector('#moodButton');
const balanceCard = document.querySelector('#balanceCard');
const toggleBalance = document.querySelector('#toggleBalance');
const moods = document.querySelector('.meme-card')
	? ['Your budget is not a suggestion box, bestie.', 'The wallet has spoken. It would like a little less drama.', 'You spent past the limit. Bold strategy.']
	: ['The budget is behaving. Suspiciously responsible.', 'Tiny entries today, fewer money mysteries later.', 'Your future self just gave this dashboard a respectful nod.'];

moodButton.addEventListener('click', () => {
	const toast = document.createElement('div');
	toast.className = 'mood-toast';
	toast.innerHTML = `<strong>MONEY MOOD</strong>${moods[Math.floor(Math.random() * moods.length)]}`;
	document.querySelectorAll('.mood-toast').forEach(item => item.remove());
	document.body.appendChild(toast);
	window.setTimeout(() => toast.remove(), 3600);
});

toggleBalance.addEventListener('click', () => {
	const hidden = balanceCard.classList.toggle('is-hidden');
	toggleBalance.textContent = hidden ? 'show' : 'hide';
});
