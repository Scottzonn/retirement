import streamlit as st
import pandas as pd
import numpy as np
import plotly.graph_objects as go

# set page configuration
st.set_page_config(
    page_title="Retirement Savings Calculator",
    page_icon="💰",
    layout="wide"
)

def calculate_vic_stamp_duty(property_value):
    """
    calculate victorian stamp duty based on current rates (2024/2025)
    note: for $960k-$2m, Victoria charges 5.5% of entire value (not marginal)
    """
    if property_value <= 25000:
        return property_value * 0.014
    elif property_value <= 130000:
        return 350 + (property_value - 25000) * 0.024
    elif property_value <= 960000:
        return 2870 + (property_value - 130000) * 0.06
    elif property_value <= 2000000:
        # for $960k-$2m: 5.5% of ENTIRE value (not marginal)
        return property_value * 0.055
    else:
        # over $2m: $110,000 + 6.5% over $2m
        return 110000 + (property_value - 2000000) * 0.065


def calculate_age_pension(mum_age, dad_age, super_balance, is_couple=True, indexation_factor=1.0):
    """
    calculate age pension based on age and assets test (September 2025 rates)
    assumes homeowner couple/single, home value excluded from assets test

    one-partner eligibility: if only one partner is pension age (67+),
    they receive half the couple rate, not the full combined rate

    indexation_factor: multiply base rates by this to account for pension indexation over time
    """
    # pension age is 67 for both genders (from 1 July 2023)
    PENSION_AGE = 67

    # base maximum fortnightly pension rates (September 2025 - corrected)
    # these are indexed by inflation over time via indexation_factor
    if is_couple:
        base_pension_fortnightly_couple = 1777.00  # combined for couple (both eligible)
        base_pension_fortnightly_single = 1178.70  # single rate
    else:
        base_pension_fortnightly_single = 1178.70

    # apply indexation
    if is_couple:
        max_pension_fortnightly_couple = base_pension_fortnightly_couple * indexation_factor
        max_pension_fortnightly_single = base_pension_fortnightly_single * indexation_factor
    else:
        max_pension_fortnightly_single = base_pension_fortnightly_single * indexation_factor

    # check if both partners are pension age
    mum_eligible = mum_age >= PENSION_AGE
    dad_eligible = dad_age >= PENSION_AGE

    # determine payment rate
    if is_couple:
        if mum_eligible and dad_eligible:
            # both eligible: full couple rate
            max_pension_fortnightly = max_pension_fortnightly_couple
        elif mum_eligible or dad_eligible:
            # only one eligible: half the couple rate
            max_pension_fortnightly = max_pension_fortnightly_couple / 2
        else:
            # neither eligible
            return 0
    else:
        max_pension_fortnightly = max_pension_fortnightly_single

    # annual pension
    max_pension_annual = max_pension_fortnightly * 26

    # assets test thresholds for homeowners (September 2025 - corrected)
    if is_couple:
        asset_free_area = 481500
        cutoff_threshold = 1074000
    else:
        asset_free_area = 321500  # corrected from 314000
        cutoff_threshold = 714500  # corrected from 695000

    # reduction rate: $3 per fortnight for every $1000 over free area
    reduction_per_1000 = 3 * 26  # annual

    if super_balance <= asset_free_area:
        return max_pension_annual
    elif super_balance >= cutoff_threshold:
        return 0
    else:
        excess = super_balance - asset_free_area
        reduction = (excess / 1000) * reduction_per_1000
        pension = max(0, max_pension_annual - reduction)
        return pension


def project_retirement_savings(
    initial_super,
    new_house_price,
    sale_proceeds,
    current_col,
    future_col,
    mum_age,
    dad_age,
    investment_return,
    inflation_rate,
    pension_indexation_rate,
    years
):
    """
    project retirement savings over time
    pension_indexation_rate: separate rate for pension growth (often more conservative than inflation)
    """
    # calculate stamp duty
    stamp_duty = calculate_vic_stamp_duty(new_house_price)

    # calculate house purchase shortfall
    house_shortfall = new_house_price + stamp_duty - sale_proceeds

    # initial super after house purchase
    super_balance = max(0, initial_super - house_shortfall)

    # storage for projections
    results = []

    for year in range(years + 1):
        current_mum_age = mum_age + year
        current_dad_age = dad_age + year

        # calculate pension indexation factor (using separate conservative rate)
        pension_indexation = (1 + pension_indexation_rate) ** year

        # calculate pension (using couple calculation, checks both partners' eligibility)
        pension_income = calculate_age_pension(
            current_mum_age,
            current_dad_age,
            super_balance,
            is_couple=True,
            indexation_factor=pension_indexation
        )

        # calculate cost of living for this year
        # transition from current to future COL over first 5 years
        if year == 0:
            col = current_col
        else:
            # apply inflation to cost of living
            col = current_col * ((1 + inflation_rate) ** year)
            # gradually transition to future COL over 5 years
            transition_factor = min(year / 5, 1.0)
            col = current_col * ((1 + inflation_rate) ** year) * (1 - transition_factor) + \
                  future_col * ((1 + inflation_rate) ** year) * transition_factor

        # withdrawal needed (cost of living minus pension)
        withdrawal_needed = max(0, col - pension_income)

        # cap withdrawal at available super balance (can't withdraw more than you have)
        # apply returns first to see how much is available for withdrawal
        super_with_returns = super_balance * (1 + investment_return) if year < years else super_balance
        actual_withdrawal = min(withdrawal_needed, super_with_returns)

        # if super is depleted, no withdrawals possible
        if super_balance <= 0:
            actual_withdrawal = 0

        # store results before updating
        results.append({
            'Year': year,
            'Age (Mum)': current_mum_age,
            'Age (Dad)': current_dad_age,
            'Super Balance': super_balance,
            'Pension Income': pension_income,
            'Cost of Living': col,
            'Withdrawal': actual_withdrawal
        })

        # update super balance for next year
        if year < years:
            # apply investment returns
            super_balance = super_balance * (1 + investment_return)
            # subtract actual withdrawal
            super_balance = max(0, super_balance - actual_withdrawal)

    df = pd.DataFrame(results)

    # calculate key metrics
    years_until_depleted = None
    for i, row in df.iterrows():
        if row['Super Balance'] <= 0:
            years_until_depleted = row['Year']
            break

    return df, stamp_duty, house_shortfall, years_until_depleted


# streamlit app
st.title("💰 Retirement Savings Projection")
st.markdown("### Understanding how your retirement savings will progress")

# sidebar for inputs
st.sidebar.header("Configuration")

st.sidebar.subheader("Current Situation")
initial_super = st.sidebar.number_input(
    "Current Super Balance ($)",
    min_value=0,
    value=1000000,
    step=10000,
    format="%d"
)

sale_proceeds = st.sidebar.number_input(
    "Proceeds from Current House Sale ($)",
    min_value=0,
    value=1100000,
    step=10000,
    format="%d"
)

st.sidebar.subheader("New House")
new_house_price = st.sidebar.slider(
    "New House Price ($)",
    min_value=500000,
    max_value=2000000,
    value=1300000,
    step=10000,
    format="$%d"
)

st.sidebar.subheader("Living Costs")
current_col = st.sidebar.slider(
    "Current Cost of Living ($/year)",
    min_value=30000,
    max_value=150000,
    value=80000,
    step=5000,
    format="$%d"
)

future_col = st.sidebar.slider(
    "Future Cost of Living ($/year)",
    min_value=30000,
    max_value=150000,
    value=70000,
    step=5000,
    format="$%d"
)

st.sidebar.subheader("Ages")
mum_age = st.sidebar.number_input("Mum's Current Age", min_value=60, max_value=80, value=65, step=1)
dad_age = st.sidebar.number_input("Dad's Current Age", min_value=60, max_value=80, value=68, step=1)

st.sidebar.subheader("Investment Assumptions")
investment_return = st.sidebar.slider(
    "Expected Investment Return (%/year)",
    min_value=0.0,
    max_value=15.0,
    value=6.0,
    step=0.5,
    format="%.1f%%"
) / 100

inflation_rate = st.sidebar.slider(
    "Expected Inflation Rate (%/year)",
    min_value=0.0,
    max_value=10.0,
    value=2.5,
    step=0.5,
    format="%.1f%%"
) / 100

pension_indexation_rate = st.sidebar.slider(
    "Pension Indexation Rate (%/year)",
    min_value=0.0,
    max_value=5.0,
    value=2.0,
    step=0.25,
    format="%.2f%%",
    help="Age Pension is indexed to inflation, but using a conservative rate (2.0%) is prudent for long-term projections. Historical range: 2.0-2.5%"
) / 100

projection_years = st.sidebar.slider(
    "Projection Period (years)",
    min_value=10,
    max_value=40,
    value=30,
    step=5
)

# run projection
df, stamp_duty, house_shortfall, years_depleted = project_retirement_savings(
    initial_super,
    new_house_price,
    sale_proceeds,
    current_col,
    future_col,
    mum_age,
    dad_age,
    investment_return,
    inflation_rate,
    pension_indexation_rate,
    projection_years
)

# calculate initial pension (year 0)
initial_pension = df.iloc[0]['Pension Income']
initial_super_after_house = df.iloc[0]['Super Balance']

# display key metrics
st.subheader("📊 Key Financial Metrics")

# first row - pension and super
col1, col2, col3 = st.columns(3)

with col1:
    st.metric(
        "Age Pension (Year 1)",
        f"${initial_pension:,.0f}/year",
        help="Based on super balance after house purchase and current Age Pension rates (September 2025)"
    )
    fortnightly = initial_pension / 26
    st.caption(f"(${fortnightly:,.2f} per fortnight combined)")

with col2:
    st.metric("Super After House", f"${initial_super_after_house:,.0f}")
    # show pension eligibility status
    if initial_super_after_house <= 481500:
        st.caption("✅ Full pension eligible")
    elif initial_super_after_house >= 1074000:
        st.caption("❌ No pension (assets too high)")
    else:
        st.caption("⚠️ Partial pension eligible")

with col3:
    if years_depleted is not None:
        st.metric("Years Until Depleted", f"{years_depleted} years", delta="⚠️", delta_color="inverse")
    else:
        st.metric("Years Until Depleted", "Never! 🎉", delta_color="off")

# second row - house costs
st.markdown("##### House Purchase Breakdown")
col4, col5, col6 = st.columns(3)

with col4:
    st.metric("New House Price", f"${new_house_price:,.0f}")

with col5:
    st.metric("Stamp Duty", f"${stamp_duty:,.0f}")

with col6:
    st.metric("House Shortfall", f"${house_shortfall:,.0f}",
              help="Amount withdrawn from super: (New house + Stamp duty - Sale proceeds)")

st.markdown("---")

# create visualizations
st.subheader("📈 Projections Over Time")

# create tabs for different views
tab1, tab2, tab3 = st.tabs(["Super Balance", "Super Balance & Pension Income", "Total Income Breakdown"])

with tab1:
    # super balance chart
    fig1 = go.Figure()

    fig1.add_trace(go.Scatter(
        x=df['Year'],
        y=df['Super Balance'],
        mode='lines',
        name='Super Balance',
        line=dict(color='#1f77b4', width=3),
        fill='tozeroy',
        fillcolor='rgba(31, 119, 180, 0.2)'
    ))

    fig1.update_layout(
        title="Retirement Super Balance Projection",
        xaxis_title="Years from Now",
        yaxis_title="Super Balance ($)",
        hovermode='x unified',
        height=500,
        yaxis=dict(tickformat='$,.0f'),
        template='plotly_white'
    )

    # add vertical line where super hits zero
    if years_depleted is not None:
        fig1.add_vline(
            x=years_depleted,
            line_dash="dot",
            line_color="red",
            annotation_text=f"Super depleted (Year {years_depleted})",
            annotation_position="top",
            annotation_font_color="red"
        )

    st.plotly_chart(fig1, use_container_width=True)

with tab2:
    # combined chart with dual y-axes
    fig2 = go.Figure()

    # super balance on left y-axis
    fig2.add_trace(go.Scatter(
        x=df['Year'],
        y=df['Super Balance'],
        mode='lines',
        name='Super Balance',
        line=dict(color='#1f77b4', width=3),
        yaxis='y1'
    ))

    # pension income on right y-axis
    fig2.add_trace(go.Scatter(
        x=df['Year'],
        y=df['Pension Income'],
        mode='lines',
        name='Age Pension Income',
        line=dict(color='#2ca02c', width=3),
        yaxis='y2'
    ))

    fig2.update_layout(
        title="Super Balance vs Pension Income Over Time",
        xaxis_title="Years from Now",
        yaxis=dict(
            title=dict(text="Super Balance ($)", font=dict(color='#1f77b4')),
            tickformat='$,.0f',
            tickfont=dict(color='#1f77b4')
        ),
        yaxis2=dict(
            title=dict(text="Annual Pension Income ($)", font=dict(color='#2ca02c')),
            tickformat='$,.0f',
            tickfont=dict(color='#2ca02c'),
            overlaying='y',
            side='right'
        ),
        hovermode='x unified',
        height=500,
        template='plotly_white',
        legend=dict(orientation='h', yanchor='bottom', y=1.02, xanchor='right', x=1)
    )

    # add vertical line where super hits zero
    if years_depleted is not None:
        fig2.add_vline(
            x=years_depleted,
            line_dash="dot",
            line_color="red",
            annotation_text=f"Super depleted (Year {years_depleted})",
            annotation_position="top",
            annotation_font_color="red"
        )

    st.plotly_chart(fig2, use_container_width=True)

    st.info("""
    💡 **Note:** As your super balance decreases, your Age Pension entitlement increases due to the assets test.
    When super drops below $481,500, you become eligible for the full pension of $46,202/year.
    """)

with tab3:
    # calculate total income for each year
    df['Total Income'] = df['Withdrawal'] + df['Pension Income']

    # create stacked area chart
    fig3 = go.Figure()

    # add pension income (bottom layer)
    fig3.add_trace(go.Scatter(
        x=df['Year'],
        y=df['Pension Income'],
        mode='lines',
        name='Pension Income',
        line=dict(color='#2ca02c', width=0),
        fillcolor='rgba(44, 160, 44, 0.6)',
        fill='tozeroy',
        stackgroup='one'
    ))

    # add super withdrawals (top layer)
    fig3.add_trace(go.Scatter(
        x=df['Year'],
        y=df['Withdrawal'],
        mode='lines',
        name='Super Withdrawals',
        line=dict(color='#ff7f0e', width=0),
        fillcolor='rgba(255, 127, 14, 0.6)',
        fill='tonexty',
        stackgroup='one'
    ))

    # add total income line on top
    fig3.add_trace(go.Scatter(
        x=df['Year'],
        y=df['Total Income'],
        mode='lines',
        name='Total Income',
        line=dict(color='#1f77b4', width=3, dash='dash'),
    ))

    fig3.update_layout(
        title="Annual Income Breakdown",
        xaxis_title="Years from Now",
        yaxis=dict(
            title="Annual Income ($)",
            tickformat='$,.0f'
        ),
        hovermode='x unified',
        height=500,
        template='plotly_white',
        legend=dict(orientation='h', yanchor='bottom', y=1.02, xanchor='right', x=1)
    )

    # add vertical line where super hits zero
    if years_depleted is not None:
        fig3.add_vline(
            x=years_depleted,
            line_dash="dot",
            line_color="red",
            annotation_text=f"Super depleted (Year {years_depleted})",
            annotation_position="top",
            annotation_font_color="red"
        )

    st.plotly_chart(fig3, use_container_width=True)

    # show summary statistics
    col1, col2, col3 = st.columns(3)

    with col1:
        avg_pension = df['Pension Income'].mean()
        st.metric("Average Annual Pension", f"${avg_pension:,.0f}")

    with col2:
        avg_withdrawal = df['Withdrawal'].mean()
        st.metric("Average Annual Super Withdrawal", f"${avg_withdrawal:,.0f}")

    with col3:
        avg_total = df['Total Income'].mean()
        st.metric("Average Total Income", f"${avg_total:,.0f}")

    if years_depleted is not None:
        st.info(f"""
        💡 **Note:** The stacked area shows how your income sources shift over time.
        - **Green area**: Pension income (increases as super decreases)
        - **Orange area**: Super withdrawals (stops at Year {years_depleted} when super is depleted)
        - **Blue dashed line**: Total annual income

        After Year {years_depleted}, you'll rely entirely on pension income of approximately ${df[df['Year'] >= years_depleted]['Pension Income'].iloc[0]:,.0f}/year.
        """)
    else:
        st.info("""
        💡 **Note:** The stacked area shows how your income sources shift over time.
        - **Green area**: Pension income (increases as super decreases)
        - **Orange area**: Super withdrawals
        - **Blue dashed line**: Total annual income

        Your super is projected to last throughout the entire projection period!
        """)

# show detailed breakdown
with st.expander("📊 View Detailed Year-by-Year Breakdown"):
    # format currency columns
    display_df = df.copy()
    display_df['Super Balance'] = display_df['Super Balance'].apply(lambda x: f"${x:,.0f}")
    display_df['Pension Income'] = display_df['Pension Income'].apply(lambda x: f"${x:,.0f}")
    display_df['Cost of Living'] = display_df['Cost of Living'].apply(lambda x: f"${x:,.0f}")
    display_df['Withdrawal'] = display_df['Withdrawal'].apply(lambda x: f"${x:,.0f}")
    display_df['Total Income'] = display_df['Total Income'].apply(lambda x: f"${x:,.0f}")

    st.dataframe(display_df, use_container_width=True, hide_index=True)

# additional insights
st.markdown("---")
st.subheader("💡 Key Insights")

final_balance = df.iloc[-1]['Super Balance']
total_withdrawn = df['Withdrawal'].sum()
total_pension = df['Pension Income'].sum()

col1, col2 = st.columns(2)

with col1:
    st.info(f"""
    **House Purchase Impact:**
    - New house: ${new_house_price:,.0f}
    - Stamp duty: ${stamp_duty:,.0f}
    - Total cost: ${new_house_price + stamp_duty:,.0f}
    - Less sale proceeds: ${sale_proceeds:,.0f}
    - **Net impact on super: ${house_shortfall:,.0f}**
    """)

with col2:
    st.success(f"""
    **Over {projection_years} years:**
    - Total pension received: ${total_pension:,.0f}
    - Total withdrawn from super: ${total_withdrawn:,.0f}
    - Final super balance: ${final_balance:,.0f}
    """)

# warnings
if years_depleted is not None and years_depleted < 20:
    st.warning(f"⚠️ Warning: Super is projected to be depleted in {years_depleted:.0f} years. Consider reducing expenses or adjusting the house budget.")
elif final_balance < 100000:
    st.warning("⚠️ Warning: Super balance is running low in later years. Monitor your spending carefully.")
else:
    st.success("✅ Your retirement savings appear sustainable over this projection period!")
