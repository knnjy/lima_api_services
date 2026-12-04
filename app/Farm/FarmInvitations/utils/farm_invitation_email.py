from html import escape


def build_farm_invitation_email(
    frontend_url: str,
    farm_id: object,
    role_id: object,
    token: str,
) -> tuple[str, str]:
    frontend_url_text = escape(frontend_url, quote=True)
    farm_id_text = escape(str(farm_id))
    role_id_text = escape(str(role_id))
    token_text = escape(token)

    html = (
        '<div style="font-family: Arial, sans-serif; '
        'max-width: 600px; margin: 0 auto; padding: 30px; '
        'color: #333333; line-height: 1.6;">'

        '<h2 style="color: #2e5d46; margin-bottom: 20px;">'
        'Farm Invitation'
        '</h2>'

        '<p>Hello,</p>'

        '<p>You have been invited to join a farm on '
        '<strong>LiMa</strong>.</p>'

        '<p>Please find your invitation details below:</p>'

        '<div style="background-color: #f5f7f5; padding: 18px; '
        'border-radius: 6px; margin: 20px 0;">'

        f'<p style="margin: 5px 0;">Farm ID: '
        f'<strong>{farm_id_text}</strong></p>'

        f'<p style="margin: 5px 0;">Assigned Role ID: '
        f'<strong>{role_id_text}</strong></p>'

        f'<p style="margin: 5px 0;">Invitation Token:</p>'

        f'<p style="background-color: #ffffff; padding: 12px; '
        f'border: 1px solid #dddddd; border-radius: 4px; '
        f'font-weight: bold; word-break: break-all;">'
        f'{token_text}</p>'

        '</div>'

        '<p>To accept this invitation, visit LiMa using the link below '
        'and sign in or create an account.</p>'

        f'<p style="margin: 25px 0;">'
        f'<a href="{frontend_url_text}" '
        'style="background-color: #2e5d46; color: #ffffff; '
        'padding: 12px 24px; text-decoration: none; '
        'border-radius: 5px; display: inline-block;">'
        'Open LiMa</a></p>'

        '<p>If you did not expect this invitation, you may safely '
        'disregard this email.</p>'

        '<p>Best regards,<br><strong>LiMa Team</strong></p>'

        '</div>'
    )

    text = (
        "FARM INVITATION\n"
        "===============\n\n"

        "Hello,\n\n"

        "You have been invited to join a farm on LiMa.\n\n"

        "INVITATION DETAILS\n"
        f"Farm ID: {farm_id}\n"
        f"Assigned Role ID: {role_id}\n"
        f"Invitation Token: {token}\n\n"

        "To accept this invitation, visit the link below "
        "and sign in or create an account:\n"
        f"{frontend_url}\n\n"

        "If you did not expect this invitation, you may "
        "safely disregard this email.\n\n"

        "Best regards,\n"
        "LiMa Team"
    )

    return html, text
