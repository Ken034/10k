import { clampText, fmtMillions, fmtNum } from './format'

function derivedMilestones(report) {
  const history = report.history || {}
  const years = history.fiscal_years || []
  if (!years.length) return []
  const revenue = history.income?.revenue || []
  const dps = history.per_share?.dps || []
  const eps = history.per_share?.eps || []
  const items = []
  const first = years[0]
  const last = years[years.length - 1]
  if (revenue[0] != null) {
    items.push({ year: first, text: `Opens our ten-year record with revenue of ${fmtMillions(revenue[0])} million.` })
  }
  const firstDiv = years.find((year, i) => dps[i] != null && dps[i] > 0)
  if (firstDiv != null) {
    items.push({ year: firstDiv, text: `First dividend in the record: ${fmtNum(dps[years.indexOf(firstDiv)], 2)} per share.` })
  }
  const peak = revenue.reduce((best, value, i) => (value != null && (best == null || value > revenue[best]) ? i : best), null)
  if (peak != null && years[peak] !== last) {
    items.push({ year: years[peak], text: `Record revenue of ${fmtMillions(revenue[peak])} million before the latest year.` })
  }
  if (revenue[years.length - 1] != null) {
    items.push({
      year: last,
      text: `Latest reported revenue ${fmtMillions(revenue[years.length - 1])} million${
        eps[years.length - 1] != null ? `, EPS ${fmtNum(eps[years.length - 1], 2)}` : ''
      }.`,
    })
  }
  return items
}

export default function DetailRail({ report }) {
  const { story, business, footnotes, meta } = report
  const milestones = (story?.milestones?.length ? story.milestones : derivedMilestones(report)).slice(0, 7)
  const paragraphs = (story?.paragraphs || []).slice(0, 2)
  const intro = story?.intro && !paragraphs.length ? story.intro : null

  return (
    <aside className="report-rail report-rail-right">
      <section className="report-panel report-story">
        <h2>History &amp; development</h2>
        {milestones.length ? (
          <ol className="report-timeline">
            {milestones.map((item) => (
              <li key={`${item.year}-${item.text.slice(0, 24)}`}>
                <span className="report-timeline-year">{item.year}</span>
                <p>{item.text}</p>
              </li>
            ))}
          </ol>
        ) : (
          <p className="muted">No published history available for this issuer yet.</p>
        )}
        {intro ? <p className="report-story-text">{clampText(intro, 420)}</p> : null}
        {paragraphs.map((text, index) => (
          <p className="report-story-text" key={index}>
            {clampText(text, 420)}
          </p>
        ))}
        <div className="report-kv">
          <span>Industry</span>
          <strong>{business?.industry || '–'}</strong>
        </div>
        <div className="report-kv">
          <span>Employees</span>
          <strong>{business?.employees ? business.employees.toLocaleString('en-US') : '–'}</strong>
        </div>
        <div className="report-kv">
          <span>Website</span>
          <strong className="report-website">{business?.website || '–'}</strong>
        </div>
        {story?.url ? (
          <p className="report-note">
            Text adapted from{' '}
            <a href={story.url} target="_blank" rel="noreferrer">
              {story.source || 'Wikipedia'}
            </a>
            , licensed under{' '}
            <a href="https://creativecommons.org/licenses/by-sa/4.0/" target="_blank" rel="noreferrer">
              CC BY-SA 4.0
            </a>
            ; contributors listed in the article history. Edited by COMLB.
          </p>
        ) : (
          <p className="report-note">Milestones summarised from COMLB research notes and the statement record.</p>
        )}
      </section>

      <section className="report-panel report-footnotes">
        <h2>Footnotes</h2>
        <ol>
          {(footnotes || []).map((note, index) => (
            <li key={index}>{note}</li>
          ))}
        </ol>
        <p className="report-disclaimer">
          Prepared from public filings and Yahoo Finance quotes. Figures are in{' '}
          {meta.reporting_currency} unless stated; prices in {meta.trading_currency}. History narrative is
          summarised from public sources and is not investment advice. Layout is COMLB&apos;s own and is not
          affiliated with Value Line; no Value Line logo, trade dress or ranking names are used.
        </p>
      </section>
    </aside>
  )
}